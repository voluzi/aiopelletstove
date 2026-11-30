import asyncio
from copy import deepcopy

import pytest
from aioresponses import CallbackResult

from aiopelletstove import PelletStove, PelletStoveConnectionError, PowerState, client
from aiopelletstove import registers as r

URL = "http://stove.example/ajax/get-registers"
SET_URL = "http://stove.example/ajax/set-register"


class CachedBoard:
    def __init__(self, frames):
        self.live = deepcopy(frames)
        self.cached = deepcopy(frames)
        self.active = None
        self.now = 0.0
        self.refresh_at = 0.0
        self.requests = []
        self.toggles = 0
        self.fail_category = None
        self.pause_category = None
        self.request_arrived = asyncio.Event()
        self.release_response = asyncio.Event()

    def advance(self, seconds):
        self.now += seconds
        if self.active is not None and self.now >= self.refresh_at:
            self.cached[self.active] = deepcopy(self.live[self.active])
            self.refresh_at = self.now + 0.75

    async def sleep(self, seconds):
        await asyncio.sleep(0)
        self.advance(seconds)

    def change(self, register, value):
        for row in self.live[register.category][register.memory]:
            if row[1] == register.reg_id:
                row[2] = int(value)
                return
        raise AssertionError(f"Missing fake register {register.name}")

    def select(self, category):
        if category != self.active:
            self.active = category
            self.refresh_at = self.now + 0.75

    async def read_or_toggle(self, url, *, data, **kwargs):
        if data["key"] == "022":
            self.toggles += 1
            self.requests.append("toggle")
            row = next(row for row in self.live[2]["ram"] if row[1] == 33)
            row[2] = 0 if row[2] == 4 else 4
            return CallbackResult(payload={"result": True})
        category = int(data["category"])
        self.requests.append(category)
        sample = deepcopy(self.cached[category])
        self.select(category)
        if category == self.fail_category:
            self.fail_category = None
            return CallbackResult(status=503, reason="Service Unavailable")
        if category == self.pause_category:
            self.pause_category = None
            self.request_arrived.set()
            await self.release_response.wait()
        return CallbackResult(payload=sample)

    def write(self, url, *, data, **kwargs):
        for register in r.REGISTERS:
            if register.memory == "eep" and register.reg_id == int(data["regId"]):
                self.change(register, int(data["value"]))
                return CallbackResult(payload={"result": True})
        raise AssertionError(f"Unexpected fake write: {data}")


@pytest.fixture
def board(http, frames, monkeypatch):
    fake = CachedBoard(frames)
    monkeypatch.setattr(client, "monotonic", lambda: fake.now, raising=False)
    monkeypatch.setattr(client, "sleep", fake.sleep, raising=False)
    http.post(URL, callback=fake.read_or_toggle, repeat=True)
    http.post(SET_URL, callback=fake.write, repeat=True)
    return fake


async def test_state_polls_follow_the_stove_and_leave_common_active(board):
    async with PelletStove("stove.example") as stove:
        assert (await stove.async_get_state()).fan_speed == 860
        board.change(r.FAN_SPEED, 123)
        board.advance(10)
        assert (await stove.async_get_state()).fan_speed == 1480
    assert board.active == 2


@pytest.mark.parametrize("on", [True, False])
async def test_absolute_power_ignores_stale_cache_after_external_switch(board, on):
    board.change(r.POWER_STATE, PowerState.OFF if on else PowerState.RUNNING)
    async with PelletStove("stove.example") as stove:
        board.select(2)
        board.advance(1)
        await stove.async_read(r.POWER_STATE)
        board.select(11)
        board.change(r.POWER_STATE, PowerState.RUNNING if on else PowerState.OFF)
        board.advance(10)

        await stove.async_set_power(on)

    assert board.toggles == 0


async def test_poll_cannot_switch_categories_during_power_decision(board):
    board.change(r.POWER_STATE, PowerState.OFF)
    board.pause_category = 2
    async with PelletStove("stove.example") as stove, asyncio.timeout(5):
        power = asyncio.create_task(stove.async_set_power(False))
        try:
            await board.request_arrived.wait()
            poll = asyncio.create_task(stove.async_get_state(include_diagnostics=False))
            await asyncio.sleep(0)
        finally:
            board.release_response.set()
        await power
        state = await poll

    assert board.toggles == 0
    assert state.power_state is PowerState.OFF
    assert board.requests[:3] == [2, 2, 11]


async def test_refresh_uses_new_preferences_and_diagnostics(board):
    board.change(r.BUZZER, True)
    board.change(r.LAST_ALARM, 7)
    async with PelletStove("stove.example") as stove:
        state = await stove.async_get_state()

    assert (state.buzzer, state.last_alarm) == (True, 7)


async def test_fast_poll_reuses_caches_and_skips_settle_when_ready(board):
    async with PelletStove("stove.example") as stove:
        seeded = await stove.async_get_state(
            include_preferences=False, include_diagnostics="cached"
        )
        assert seeded.standby_mode
        assert seeded.last_alarm is None
        full = await stove.async_get_state()
        board.change(r.BUZZER, True)
        board.change(r.LAST_ALARM, 7)
        board.change(r.FAN_SPEED, 123)
        board.advance(10)
        board.requests.clear()
        before = board.now

        state = await stove.async_get_state(
            include_preferences=False, include_diagnostics="cached"
        )

        assert board.requests == [2]
        assert board.now == before
        assert state.fan_speed == 1480
        assert (state.buzzer, state.last_alarm) == (full.buzzer, full.last_alarm)
        board.change(r.FAN_SPEED, 98)
        immediate = await stove.async_get_state(
            include_preferences=False, include_diagnostics=False
        )
        assert immediate.fan_speed == 1230
        assert immediate.last_alarm is None


@pytest.mark.parametrize("interruption", ["error", "cancel_request", "cancel_settle"])
async def test_interrupted_category_switch_requires_common_to_settle(
    board, interruption, monkeypatch
):
    async with PelletStove("stove.example") as stove, asyncio.timeout(5):
        await stove.async_get_state()
        board.advance(10)
        if interruption == "error":
            board.fail_category = 11
            with pytest.raises(PelletStoveConnectionError):
                await stove.async_read(r.BUZZER)
        else:

            async def pause_settle(seconds):
                board.request_arrived.set()
                await board.release_response.wait()

            with monkeypatch.context() as timing:
                if interruption == "cancel_request":
                    board.pause_category = 11
                else:
                    timing.setattr(client, "sleep", pause_settle)
                read = asyncio.create_task(stove.async_read(r.BUZZER))
                await board.request_arrived.wait()
                read.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await read
        assert board.active == 11
        board.change(r.FAN_SPEED, 123)
        board.advance(10)

        state = await stove.async_get_state(
            include_preferences=False, include_diagnostics=False
        )

    assert state.fan_speed == 1480
    assert board.active == 2


async def test_fan_write_preserves_the_live_setting_of_the_other_channel(board):
    async with PelletStove("stove.example") as stove:
        await stove.async_get_state(include_diagnostics=False)
        board.change(r.FAN_REGULATION, 18)
        await stove.async_set_fan_regulation("fan2", "4")
        assert board.live[11]["eep"][3][2] == 20

        state = await stove.async_get_state(
            include_preferences=False, include_diagnostics=False
        )

    assert (state.fan2_regulation, state.fan3_regulation) == ("4", "1")


async def test_write_readback_waits_for_the_updated_register(board):
    async with PelletStove("stove.example") as stove:
        assert await stove.async_write(r.TARGET_TEMPERATURE, 24) == 24
