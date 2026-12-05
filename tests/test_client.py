import asyncio

import aiohttp
import pytest
from aioresponses import CallbackResult

from aiopelletstove import (
    PelletStove,
    PelletStoveAuthError,
    PelletStoveConnectionError,
    PelletStovePowerOutcomeUnknownError,
    PelletStoveReadOnlyError,
    PelletStoveRejectedError,
    PelletStoveResponseError,
    PelletStoveValueError,
    PowerResult,
    PowerState,
    client,
)
from aiopelletstove import registers as r

URL = "http://stove.example/ajax/get-registers"
SET_URL = "http://stove.example/ajax/set-register"
LOGIN_URL = "http://stove.example/ajax/login"


@pytest.fixture(autouse=True)
def request_clock(monkeypatch):
    now = 0.0

    def clock():
        return now

    async def sleep(seconds):
        nonlocal now
        await asyncio.sleep(0)
        now += seconds

    monkeypatch.setattr(client, "monotonic", clock)
    monkeypatch.setattr(client, "sleep", sleep)
    return clock, sleep


def _mock_register_reads(http, frames):
    http.post(
        URL, callback=lambda url, **kw: _register_reply(kw["data"], frames), repeat=True
    )


async def test_state_decodes_all_categories(http, frames):
    _mock_register_reads(http, frames)
    async with PelletStove("stove.example") as stove:
        state = await stove.async_get_state()
    assert state.air_temperature == 21.5
    assert state.flue_temperature == 118
    assert state.fan_speed == 860
    assert state.power_state == PowerState.RUNNING
    assert state.total_hours == 4660
    assert state.partial_hours == 266
    assert state.ignition_count == 766
    assert state.fan2_regulation.value == "2"
    assert state.fan3_regulation.value == "auto"


def _register_reply(data, frames):
    if data["key"] in ("002", "022"):
        return CallbackResult(payload={"result": True})
    return CallbackResult(payload=frames[int(data["category"])])


async def test_concurrent_poll_power_and_write_never_overlap(http, frames):
    frames[2]["ram"][2][2] = 0
    in_flight = peak = 0

    async def respond(url, **kwargs):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0)
        in_flight -= 1
        return _register_reply(kwargs["data"], frames)

    http.post(URL, callback=respond, repeat=True)
    http.post(SET_URL, callback=respond, repeat=True)
    async with PelletStove("stove.example") as stove, asyncio.timeout(5):
        await asyncio.gather(
            stove.async_get_state(),
            stove.async_set_power(True),
            stove.async_write(r.TARGET_TEMPERATURE, 24),
        )
    assert peak == 1


async def test_requests_observe_minimum_idle_gaps(http, frames, request_clock):
    clock, sleep = request_clock
    requests = []

    async def respond(url, **kwargs):
        data = kwargs["data"]
        start = clock()
        await sleep(0.025)
        requests.append((data["key"], start, clock()))
        return _register_reply(data, frames)

    http.post(URL, callback=respond, repeat=True)
    http.post(SET_URL, callback=respond, repeat=True)
    async with PelletStove("stove.example") as stove, asyncio.timeout(5):
        await stove.async_read(r.POWER_STATE)
        await stove.async_write(r.TARGET_TEMPERATURE, 24)
        await stove.async_toggle_power()
        await stove.async_read(r.POWER_STATE)

    for (key, _, end), (_, start, _) in zip(requests[:-1], requests[1:], strict=True):
        gap = 0.1 if key == "020" else 0.15
        assert start - end >= gap - 1e-9


@pytest.mark.parametrize(
    "command,args,expected",
    [
        (PelletStove.async_set_power, (True,), [("020", "2")] * 2 + [("022", None)]),
        (
            PelletStove.async_write,
            (r.TARGET_TEMPERATURE, 24),
            [("002", None)] + [("020", "2")] * 2,
        ),
        (
            PelletStove.async_set_fan_regulation,
            ("fan2", "4"),
            [("020", "11")] * 2 + [("002", None)] + [("020", "11")] * 2,
        ),
    ],
    ids=["power", "write", "fan"],
)
async def test_concurrent_read_cannot_interleave_with_command(
    http, frames, command, args, expected
):
    frames[2]["ram"][2][2] = 0
    command_started = asyncio.Event()
    read_started = asyncio.Event()
    requests = []

    async def respond(url, **kwargs):
        data = kwargs["data"]
        requests.append((data["key"], data.get("category")))
        if len(requests) == 1:
            command_started.set()
            await read_started.wait()
        return _register_reply(data, frames)

    async def concurrent_read(stove):
        await command_started.wait()
        read_started.set()
        await stove.async_read(r.TOTAL_HOURS)

    http.post(URL, callback=respond, repeat=True)
    http.post(SET_URL, callback=respond, repeat=True)
    async with PelletStove("stove.example") as stove, asyncio.timeout(5):
        await asyncio.gather(command(stove, *args), concurrent_read(stove))
    assert requests == expected + [("020", "5")] * 2


@pytest.mark.parametrize("levels", [(1, 1), (0, 1, 1), (1, 0, 1), (0, 0)])
async def test_technical_read_retries_expired_auth_once(http, levels):
    calls = []
    auth_levels = iter(levels)

    def login(url, **kwargs):
        calls.append(kwargs["data"])
        return CallbackResult(payload={"logged": True})

    def read(url, **kwargs):
        calls.append(kwargs["data"])
        if next(auth_levels) == 0:
            return CallbackResult(payload={"authLevel": 0, "result": False})
        return CallbackResult(
            payload={"authLevel": 1, "eep": [[1, 0x35, 7], [1, 0x36, 11]]}
        )

    http.post(LOGIN_URL, callback=login, repeat=True)
    http.post(URL, callback=read, repeat=True)
    async with PelletStove("stove.example", pin="1234") as stove:
        if levels[-1] == 0:
            with pytest.raises(PelletStoveAuthError):
                await stove.async_read_many(r.RESELLER_REGISTERS)
        else:
            assert await stove.async_read_many(r.RESELLER_REGISTERS) == {
                "pellet_type": -2,
                "chimney_type": 2,
            }
    assert calls == [{"pin": "1234"}, {"key": "020", "category": "9"}] * len(levels)


async def test_technical_reads_authenticate_each_refresh(http, request_clock):
    clock, _ = request_clock
    reads = []
    samples = iter((10, 11, 11, 12))

    def read(url, **kwargs):
        reads.append(clock())
        return CallbackResult(
            payload={"authLevel": 1, "eep": [[1, 0x36, next(samples)]]}
        )

    http.post(LOGIN_URL, payload={"logged": True}, repeat=True)
    http.post(URL, callback=read, repeat=True)
    async with PelletStove("stove.example", pin="1234") as stove:
        assert await stove.async_read(r.CHIMNEY_TYPE) == 2
        assert await stove.async_read(r.CHIMNEY_TYPE) == 3
    assert (
        sum(
            len(calls)
            for key, calls in http.requests.items()
            if str(key[1]) == LOGIN_URL
        )
        == 4
    )
    assert reads[1] - reads[0] >= 2
    assert reads[3] - reads[2] >= 2


async def test_rejected_installer_pin_does_not_fetch_registers(http):
    http.post(LOGIN_URL, payload={"logged": False})
    async with PelletStove("stove.example", pin="1234") as stove:
        with pytest.raises(PelletStoveAuthError):
            await stove.async_read(r.CHIMNEY_TYPE)
    assert {str(key[1]) for key in http.requests} == {LOGIN_URL}


async def test_technical_read_reports_missing_auth_level(http):
    http.post(LOGIN_URL, payload={"logged": True}, repeat=True)
    http.post(URL, payload={"eep": [[1, 0x36, 9]]}, repeat=True)
    async with PelletStove("stove.example", pin="1234") as stove:
        with pytest.raises(PelletStoveAuthError, match="missing authLevel"):
            await stove.async_read(r.CHIMNEY_TYPE)


@pytest.mark.parametrize("write", [False, True])
async def test_technical_register_requires_pin(http, write):
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveAuthError):
            if write:
                await stove.async_write(r.CHIMNEY_TYPE, 0)
            else:
                await stove.async_read(r.CHIMNEY_TYPE)
    assert not http.requests


async def test_unmapped_technical_writes_do_not_reach_stove(http):
    async with PelletStove("stove.example", pin="1234") as stove:
        for register in r.EXTRACTOR_REGISTERS + r.FACTORY_REGISTERS:
            assert register.minimum is not None
            with pytest.raises(PelletStoveReadOnlyError, match=register.name):
                await stove.async_write(register, register.minimum)
    assert not http.requests


@pytest.mark.parametrize("levels", [(1,), (0, 1), (0, 0)])
async def test_technical_write_retries_expired_auth_once(http, levels):
    calls = []
    auth_levels = iter(levels)

    def login(url, **kwargs):
        calls.append(kwargs["data"])
        return CallbackResult(payload={"logged": True})

    def write(url, **kwargs):
        calls.append(kwargs["data"])
        if next(auth_levels) == 0:
            return CallbackResult(payload={"result": False, "authLevel": 0})
        return CallbackResult(payload={"result": True})

    def read(url, **kwargs):
        calls.append(kwargs["data"])
        return CallbackResult(payload={"authLevel": 1, "eep": [[1, 0x36, 0]]})

    http.post(LOGIN_URL, callback=login, repeat=True)
    http.post(SET_URL, callback=write, repeat=True)
    http.post(URL, callback=read, repeat=True)
    async with PelletStove("stove.example", pin="1234") as stove:
        with pytest.raises(PelletStoveValueError):
            await stove.async_write(r.CHIMNEY_TYPE, -10)
        if levels[-1] == 0:
            with pytest.raises(PelletStoveAuthError):
                await stove.async_write(r.CHIMNEY_TYPE, -9)
        else:
            assert await stove.async_write(r.CHIMNEY_TYPE, -9) == -9
    expected = [
        {"pin": "1234"},
        {"key": "002", "memory": "1", "regId": "54", "value": "0"},
    ] * len(levels)
    if levels[-1] == 1:
        expected += [
            {"pin": "1234"},
            {"key": "020", "category": "9"},
        ] * 2
    assert calls == expected


async def test_level_zero_poll_does_not_interrupt_technical_auth(http, frames):
    calls = []

    async def login(url, **kwargs):
        calls.append("login")
        await asyncio.sleep(0)
        return CallbackResult(payload={"logged": True})

    def read(url, **kwargs):
        category = kwargs["data"]["category"]
        calls.append(category)
        if category == "9":
            return CallbackResult(payload={"authLevel": 1, "eep": [[1, 0x36, 9]]})
        return CallbackResult(payload=frames[2])

    http.post(LOGIN_URL, callback=login, repeat=True)
    http.post(URL, callback=read, repeat=True)
    async with PelletStove("stove.example", pin="1234") as stove:
        technical, common = await asyncio.gather(
            stove.async_read(r.CHIMNEY_TYPE), stove.async_read(r.AIR_TEMPERATURE)
        )
    assert (technical, common) == (0, 21.5)
    assert calls == ["login", "9", "login", "9", "2", "2"]


async def test_off_state_zeroes_stale_values(http, frames):
    frames[2]["ram"][2][2] = 0
    _mock_register_reads(http, frames)
    async with PelletStove("stove.example") as stove:
        state = await stove.async_get_state(include_diagnostics=False)
    assert (state.current_power, state.flue_temperature, state.fan_speed) == (0, 0, 0)
    assert state.air_temperature == 21.5
    assert state.total_hours is None


@pytest.mark.parametrize(
    "state,turn_on,turn_off",
    [
        (PowerState.OFF, PowerResult.TOGGLED, PowerResult.UNCHANGED),
        (PowerState.AWAITING_FLAME_1, PowerResult.UNCHANGED, PowerResult.TOGGLED),
        (PowerState.AWAITING_FLAME_2, PowerResult.UNCHANGED, PowerResult.TOGGLED),
        (PowerState.LIGHTING, PowerResult.UNCHANGED, PowerResult.TOGGLED),
        (PowerState.RUNNING, PowerResult.UNCHANGED, PowerResult.TOGGLED),
        (PowerState.ASHPAN_CLEANING, PowerResult.UNCHANGED, PowerResult.TOGGLED),
        (PowerState.FINAL_CLEANING, PowerResult.BLOCKED, PowerResult.BLOCKED),
        (PowerState.STANDBY, PowerResult.BLOCKED, PowerResult.BLOCKED),
        (PowerState.ALARM, PowerResult.BLOCKED, PowerResult.TOGGLED),
        (PowerState.ALARM_MEMORY, PowerResult.BLOCKED, PowerResult.TOGGLED),
    ],
)
@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
async def test_absolute_power_only_toggles_when_needed(
    http, state, on, turn_on, turn_off
):
    http.post(URL, payload={"ram": [[0, 33, int(state)]], "eep": []}, repeat=2)
    expected = turn_on if on else turn_off
    if expected == PowerResult.TOGGLED:
        http.post(URL, payload={"result": True})
    async with PelletStove("stove.example") as stove:
        outcome = await stove.async_set_power(on)
    assert outcome.state == state
    assert outcome.result == expected
    calls = [call for group in http.requests.values() for call in group]
    assert [call.kwargs["data"]["key"] for call in calls] == (
        ["020", "020", "022"] if expected == PowerResult.TOGGLED else ["020", "020"]
    )


@pytest.mark.parametrize(
    "which,value,expected", [("fan2", "4", 100), ("fan3", "1", 18)]
)
async def test_fan_write_preserves_other_channel(http, which, value, expected):
    http.post(URL, payload={"ram": [], "eep": [[1, 126, 98]]}, repeat=2)
    http.post(SET_URL, payload={"result": True})
    http.post(URL, payload={"ram": [], "eep": [[1, 126, expected]]}, repeat=2)
    async with PelletStove("stove.example") as stove:
        await stove.async_set_fan_regulation(which, value)
    write = next(
        calls for key, calls in http.requests.items() if str(key[1]) == SET_URL
    )
    assert write[0].kwargs["data"] == {
        "key": "002",
        "memory": "1",
        "regId": "126",
        "value": str(expected),
    }


async def test_simultaneous_fan_writes_preserve_both_channels(http):
    packed = 98

    async def read(url, **kwargs):
        snapshot = packed
        await asyncio.sleep(0)
        return CallbackResult(payload={"ram": [], "eep": [[1, 126, snapshot]]})

    def write(url, **kwargs):
        nonlocal packed
        packed = int(kwargs["data"]["value"])
        return CallbackResult(payload={"result": True})

    http.post(URL, callback=read, repeat=True)
    http.post(SET_URL, callback=write, repeat=True)
    async with PelletStove("stove.example") as stove:
        await asyncio.gather(
            stove.async_set_fan_regulation("fan2", "4"),
            stove.async_set_fan_regulation("fan3", "1"),
        )
    assert packed == 20


@pytest.mark.parametrize(
    "body",
    [
        "broken",
        "[]",
        '{"result": false}',
        '{"ram": null}',
        '{"ram": [[0]]}',
        '{"ram": [[0, 1, "bad"]]}',
    ],
)
async def test_bad_responses_are_typed_errors(http, body):
    http.post(URL, body=body)
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveResponseError):
            await stove.async_read(r.AIR_TEMPERATURE)


@pytest.mark.parametrize("error", [aiohttp.ClientConnectionError(), TimeoutError()])
async def test_transport_errors(http, error):
    http.post(URL, exception=error)
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveConnectionError):
            await stove.async_read(r.AIR_TEMPERATURE)


async def test_missing_counter_high_byte_is_rejected(http):
    http.post(URL, payload={"eep": [[1, 234, 1]], "ram": []}, repeat=2)
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveResponseError):
            await stove.async_read(r.TOTAL_HOURS)


@pytest.mark.parametrize("operation", ["write", "toggle"])
async def test_device_rejection(http, operation):
    http.post(SET_URL if operation == "write" else URL, payload={"result": False})
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveResponseError):
            if operation == "write":
                await stove.async_write(r.POWER_LEVEL, 3)
            else:
                await stove.async_toggle_power()


async def test_injected_session_remains_open(http, frames):
    http.post(URL, payload=frames[2], repeat=2)
    async with aiohttp.ClientSession() as session:
        async with PelletStove("stove.example", session=session) as stove:
            assert await stove.async_read(r.TARGET_TEMPERATURE) == 23
        assert not session.closed


@pytest.mark.parametrize(
    "register,value,raw", [(r.TARGET_TEMPERATURE, 24, 24), (r.STANDBY_MODE, False, 0)]
)
async def test_write_returns_confirmed_readback(http, register, value, raw):
    http.post(SET_URL, payload={"result": True})
    http.post(URL, payload={"ram": [], "eep": [[1, register.reg_id, raw]]}, repeat=2)
    async with PelletStove("stove.example") as stove:
        assert await stove.async_write(register, value) == value
    write_calls = next(
        calls for key, calls in http.requests.items() if str(key[1]) == SET_URL
    )
    assert write_calls[0].kwargs["data"]["value"] == str(raw)


async def test_concurrent_power_commands_serialise_when_readback_is_immediate(http):
    # The real stove keeps the old state for a minute or more after a toggle;
    # callers must suppress repeats in that window (see async_set_power).
    state = 0
    toggles = 0

    async def respond(url, **kwargs):
        nonlocal state, toggles
        await asyncio.sleep(0)
        if kwargs["data"]["key"] == "022":
            toggles += 1
            state = 3
            return CallbackResult(payload={"result": True})
        return CallbackResult(payload={"ram": [[0, 33, state]], "eep": []})

    http.post(URL, callback=respond, repeat=True)
    async with PelletStove("stove.example") as stove:
        await asyncio.gather(stove.async_set_power(True), stove.async_set_power(True))
    assert toggles == 1


async def test_http_status_failure(http):
    http.post(URL, status=503)
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveConnectionError):
            await stove.async_read(r.POWER_STATE)


@pytest.mark.parametrize("raw", [-1, 10, 42])
@pytest.mark.parametrize("on", [False, True])
async def test_unknown_power_state_never_auto_toggles(http, raw, on):
    http.post(URL, payload={"ram": [[0, 33, raw]], "eep": []}, repeat=2)
    async with PelletStove("stove.example") as stove:
        outcome = await stove.async_set_power(on)
    assert outcome.result == PowerResult.BLOCKED
    calls = [call for group in http.requests.values() for call in group]
    assert len(calls) == 2


@pytest.mark.parametrize(
    "host", ["http://stove.example", "stove.example/path", "", "stove.example:invalid"]
)
def test_invalid_host_is_rejected(host):
    with pytest.raises(PelletStoveValueError):
        PelletStove(host)


async def test_unknown_power_state_preserves_poll(http, frames):
    frames[2]["ram"][2][2] = 42
    _mock_register_reads(http, frames)
    async with PelletStove("stove.example") as stove:
        state = await stove.async_get_state(include_diagnostics=False)
    assert state.power_state.label == "unknown_42"
    assert not state.power_state.is_on
    assert (state.current_power, state.flue_temperature, state.fan_speed) == (0, 0, 0)
    assert state.air_temperature == 21.5


@pytest.mark.parametrize(
    "raw,fan2,fan3", [(103, None, "auto"), (114, "2", None), (119, None, None)]
)
async def test_unknown_fan_channels_preserve_poll(http, frames, raw, fan2, fan3):
    frames[11]["eep"][3][2] = raw
    _mock_register_reads(http, frames)
    async with PelletStove("stove.example") as stove:
        state = await stove.async_get_state(include_diagnostics=False)
    assert state.fan2_regulation == fan2
    assert state.fan3_regulation == fan3
    assert state.power_state == PowerState.RUNNING
    assert state.air_temperature == 21.5


async def test_nonzero_boolean_preserves_poll(http, frames):
    frames[11]["eep"][1][2] = 2
    _mock_register_reads(http, frames)
    async with PelletStove("stove.example") as stove:
        state = await stove.async_get_state(include_diagnostics=False)
    assert state.buzzer is True
    assert state.air_temperature == 21.5


@pytest.mark.parametrize("which,raw", [("fan2", 114), ("fan3", 103)])
async def test_fan_write_rejects_unknown_other_channel(http, which, raw):
    http.post(URL, payload={"ram": [], "eep": [[1, 126, raw]]}, repeat=2)
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveValueError):
            await stove.async_set_fan_regulation(which, "4")
    assert all(str(key[1]) != SET_URL for key in http.requests)


@pytest.mark.parametrize(
    "toggle_reply",
    [
        {"exception": aiohttp.ClientConnectionError()},
        {"body": "not json"},
        {"payload": {"ok": 1}},
    ],
)
async def test_lost_toggle_acknowledgement_is_unknown_outcome(http, toggle_reply):
    http.post(URL, payload={"ram": [[0, 33, 0]], "eep": []}, repeat=2)
    http.post(URL, **toggle_reply)
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStovePowerOutcomeUnknownError):
            await stove.async_set_power(True)


async def test_rejected_toggle_is_not_unknown_outcome(http):
    http.post(URL, payload={"ram": [[0, 33, 0]], "eep": []}, repeat=2)
    http.post(URL, payload={"result": False})
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveRejectedError):
            await stove.async_set_power(True)


@pytest.mark.parametrize("fail_after_activation", [False, True])
async def test_failed_power_read_sends_no_toggle(http, fail_after_activation):
    if fail_after_activation:
        http.post(URL, payload={"ram": [[0, 33, 0]], "eep": []})
    http.post(URL, exception=aiohttp.ClientConnectionError())
    async with PelletStove("stove.example") as stove:
        with pytest.raises(PelletStoveConnectionError):
            await stove.async_set_power(True)
    calls = [call for group in http.requests.values() for call in group]
    assert [call.kwargs["data"]["key"] for call in calls] == ["020"] * (
        1 + fail_after_activation
    )
