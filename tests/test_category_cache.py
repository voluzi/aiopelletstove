import asyncio
from copy import deepcopy
from dataclasses import replace

import aiohttp
import pytest
from aioresponses import CallbackResult

from aiopelletstove import (
    PelletStove,
    PelletStoveConnectionError,
    PowerResult,
    PowerState,
    client,
)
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
        self.write_interruption = None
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

    async def write(self, url, *, data, **kwargs):
        for register in r.REGISTERS:
            if register.memory == "eep" and register.reg_id == int(data["regId"]):
                self.change(register, int(data["value"]))
                if self.write_interruption == "readback":
                    self.fail_category = register.category
                elif self.write_interruption == "acknowledgement":
                    raise aiohttp.ServerDisconnectedError()
                elif self.write_interruption == "cancelled":
                    self.request_arrived.set()
                    await self.release_response.wait()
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


async def test_cached_poll_is_fresh_after_an_external_category_switch(board):
    async with PelletStove("stove.example") as stove:
        assert (await stove.async_get_state()).power_state is PowerState.RUNNING
        board.select(11)
        board.change(r.POWER_STATE, PowerState.OFF)
        board.advance(10)

        state = await stove.async_get_state(
            include_preferences=False, include_diagnostics="cached"
        )

    assert state.power_state is PowerState.OFF
    assert board.active == 2


@pytest.mark.parametrize(
    "on,cached_state,live_state,expected",
    [
        (True, PowerState.OFF, PowerState.RUNNING, PowerResult.UNCHANGED),
        (False, PowerState.RUNNING, PowerState.OFF, PowerResult.UNCHANGED),
        (True, PowerState.RUNNING, PowerState.OFF, PowerResult.TOGGLED),
        (False, PowerState.OFF, PowerState.RUNNING, PowerResult.TOGGLED),
    ],
    ids=["already-on", "already-off", "toggle-on", "toggle-off"],
)
async def test_absolute_power_ignores_stale_cache_after_external_switch(
    board, on, cached_state, live_state, expected
):
    board.change(r.POWER_STATE, cached_state)
    async with PelletStove("stove.example") as stove:
        board.select(2)
        board.advance(1)
        await stove.async_read(r.POWER_STATE)
        board.select(11)
        board.change(r.POWER_STATE, live_state)
        board.advance(10)

        outcome = await stove.async_set_power(on)

    assert outcome.result is expected
    assert board.toggles == (1 if expected is PowerResult.TOGGLED else 0)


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


async def test_poll_reuses_preferences_and_diagnostics(board):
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

        state = await stove.async_get_state(
            include_preferences=False, include_diagnostics="cached"
        )

        assert set(board.requests) == {2}
        assert state.fan_speed == 1480
        assert (state.buzzer, state.last_alarm) == (full.buzzer, full.last_alarm)
        without_diagnostics = await stove.async_get_state(
            include_preferences=False, include_diagnostics=False
        )
        assert without_diagnostics.last_alarm is None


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


@pytest.mark.parametrize("interruption", ["readback", "acknowledgement", "cancelled"])
@pytest.mark.parametrize(
    "register,value",
    [(r.STANDBY_MODE, False), (replace(r.LAST_ALARM, read_only=False), 7)],
    ids=["preferences", "diagnostics"],
)
async def test_poll_refreshes_after_interrupted_write(
    board, register, value, interruption
):
    async with PelletStove("stove.example") as stove, asyncio.timeout(5):
        initial = await stove.async_get_state()
        assert getattr(initial, register.name) != value
        board.write_interruption = interruption
        if interruption == "cancelled":
            async with asyncio.TaskGroup() as group:
                write = group.create_task(stove.async_write(register, value))
                await board.request_arrived.wait()
                write.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await write
        else:
            with pytest.raises(PelletStoveConnectionError):
                await stove.async_write(register, value)

        state = await stove.async_get_state(
            include_preferences=False, include_diagnostics="cached"
        )

    assert getattr(state, register.name) == value
