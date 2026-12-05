# aiopelletstove

[![PyPI version](https://img.shields.io/pypi/v/aiopelletstove)](https://pypi.org/project/aiopelletstove/)
[![Python versions](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-3776AB)](https://pypi.org/project/aiopelletstove/)
[![Latest GitHub release](https://img.shields.io/github/v/release/voluzi/aiopelletstove)](https://github.com/voluzi/aiopelletstove/releases/latest)
[![CI](https://github.com/voluzi/aiopelletstove/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/voluzi/aiopelletstove/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A typed asyncio client for reading and controlling Wi-Fi pellet stoves over
the local Micronova-style HTTP register interface. Read a complete stove state,
write individual settings, or use the higher level power and fan controls.

## Install

```sh
python -m pip install aiopelletstove
```

## Quick start

Set `PELLET_STOVE_HOST` to your stove's local hostname or address before
running the example.

```python
import asyncio
import os

from aiopelletstove import PelletStove, StoveState


async def read_stove() -> StoveState:
    async with PelletStove(os.environ["PELLET_STOVE_HOST"]) as stove:
        return await stove.async_get_state()


state = asyncio.run(read_stove())
print(f"Room temperature: {state.air_temperature:.1f} °C")
print(f"Power state: {state.power_state.label}")
```

## API

| API | Purpose |
| --- | --- |
| `PelletStove(host, *, session=None, timeout=5.0, pin=None)` | Create a client for a hostname or address with optional port and installer PIN. |
| `async_get_state(*, include_diagnostics=True, include_preferences=True)` | Read an immutable `StoveState`, refreshing common status last. Set `include_preferences=False` to reuse preferences after their first read. Set `include_diagnostics=False` to omit the counters (`None`), or `include_diagnostics="cached"` to reuse the last counters if available. |
| `async_read(register)`, `async_read_many(registers)` | Refresh and decode registers, grouping batch reads by category. |
| `async_write(register, value)` | Validate and write a register, then return the decoded readback. |
| `async_set_power(on)` | Toggle only when the reported state requires it and return a `PowerCommandOutcome` (`toggled`, `unchanged`, or `blocked`, plus the state read under the request lock). Unknown states and `TOGGLE_BLOCKED_STATES` (final cleaning and standby) block toggles. In alarm and alarm memory, `False` resets the alarm and starts final cleaning; `True` is blocked. The stove typically reports the new power state a minute or more after a toggle and keeps the old state until then, so do not repeat the command in that window: a second toggle cancels the first. `PelletStovePowerOutcomeUnknownError` means the toggle was sent without a readable acknowledgement. |
| `async_toggle_power()` | Send the raw toggle command. Prefer `async_set_power` when you know the desired state. |
| `async_set_fan_regulation(channel, value)` | Set `fan2` or `fan3` to `off`, `1`–`5`, or `auto` while preserving the other channel. |
| `async_close()` | Close the client-owned session. The async context manager also closes it. |

Register definitions and encoding helpers live in
[`aiopelletstove.registers`](src/aiopelletstove/registers.py).
The caller remains responsible for an injected `aiohttp.ClientSession`.
Each client sends one request at a time, with an idle gap of at least 100 ms
after a read and 150 ms after a write or power toggle. Polling cannot interrupt
a command's sequence of requests. Use one client per stove to share the queue.

The WiNET module refreshes only the last requested category in the background.
Every category read selects it, waits 2 seconds, and uses the second sample.
This applies to routine polls and absolute power commands even if the client
last selected the same category: the vendor web UI or another client can change
the board's active category between requests.

For polling every 10 seconds, create one `PelletStove` at startup and keep
it for all polls. Start by reading all categories:

```python
stove = PelletStove(os.environ["PELLET_STOVE_HOST"])
state = await stove.async_get_state()
```

For routine polls between those refreshes, read only category 2 and reuse the
last preferences and counters:

```python
state = await stove.async_get_state(
    include_preferences=False, include_diagnostics="cached"
)
```

Call `await stove.async_get_state()` again when you want to refresh preferences
and counters, and `await stove.async_close()` at shutdown.

If preferences have never been read, the client reads them once to fill the
snapshot. Cached counters are `None` until the first diagnostic refresh.
Before a write, the client discards any cached snapshot for that register's
category. The next poll that uses it refreshes the snapshot even if the write
failed or was cancelled.

Unknown power codes retain their integer value with a label of
`unknown_<code>` and `is_known=False`. The enum reports both active heating and
ashpan cleaning as `on`. Off and unknown states zero stale power, flue
temperature, and fan speed. A fan channel with an unsupported code is `None`;
the client refuses a write that would overwrite an unknown setting on the
other channel.

### Technical registers

Pass the installer PIN as a string to access level-1 settings through the same
register methods. `EXTRACTOR_REGISTERS` and `FACTORY_REGISTERS` are read-only
until their settings are mapped against the panel. `CANALIZATION_REGISTERS`,
`TECHNICIAN_REGISTERS` (addresses `0x25`–`0x2F`), and `RESELLER_REGISTERS`
are readable and writable. All five groups and the combined
`TECHNICAL_REGISTERS` tuple are available from `aiopelletstove`. Individual
definitions are in `aiopelletstove.registers`.

Category 6 addresses `0x3D` and `0x3E` are exposed as fan 3 speed settings. On
stoves with a mechanical cleaner, those addresses control cleaner cadence and
duration. Technician addresses `0x30`–`0x34` are omitted because their meanings
vary by model.

The client logs in before each technical request, including both requests in a
category refresh, and retries a request once if authentication expires.
Technical reads always refresh the category. Login and the next request must
share a keep-alive connection; a session that uses `force_close=True` breaks
authentication. Standard registers do not require a PIN. Register writes
validate the requested value against the register's range and encodable steps.
The clock, chrono schedules, and test output actuators are not supported.

## Errors

| Error | Meaning |
| --- | --- |
| `PelletStoveError` | Base class for client and protocol errors |
| `PelletStoveAuthError` | Missing or rejected installer PIN, missing authentication level, or an expired authentication window after retry |
| `PelletStoveConnectionError` | HTTP transport failure or timeout |
| `PelletStoveResponseError` | Malformed, incomplete, or rejected response |
| `PelletStoveRejectedError` | Explicit rejection by the stove; a `PelletStoveResponseError` |
| `PelletStovePowerOutcomeUnknownError` | A power toggle was sent but its acknowledgement was lost or unreadable |
| `PelletStoveReadOnlyError` | Attempted write to a read-only register |
| `PelletStoveValueError` | Invalid host or unsupported or out-of-range input; also a `ValueError` |

## Compatibility

Requires Python **3.11 or later** and `aiohttp>=3.9,<4`. CI tests Python 3.11,
3.12, 3.13, and 3.14. The package includes type information.

The stove's Wi-Fi module and firmware must expose the local HTTP form API
and the RAM and EEPROM registers defined in this package. Compatibility
depends on the register layout; the package does not verify models by name.
Requests use plain HTTP. A timeout applies to each request, so operations
spanning several categories can take longer than one timeout.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and test instructions,
[CHANGELOG.md](CHANGELOG.md) for release notes, and [SECURITY.md](SECURITY.md)
for private vulnerability reporting.

## License

[MIT](LICENSE).
