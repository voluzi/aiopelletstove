# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/).

## [1.4.0] - 2026-12-05

### Added

- Optional installer PIN authentication for reading and writing technical
  registers, with one retry for an expired authentication window.
- Writable canalization, reseller, and unambiguous technician registers.
  Extractor and factory registers are read-only until mapped against the panel.

## [1.3.0] - 2026-12-02

### Added

- Allow `async_set_power(False)` to reset an alarm or alarm memory and start
  final cleaning. Turning on remains blocked in both alarm states.

## [1.2.0] - 2026-11-30

### Added

- State polls can reuse cached preferences and diagnostics while reading only
  common status.

### Fixed

- Select, settle, and read every requested category, including common status
  on every poll, so a category switch by another reader does not leave polling
  stuck on stale values. Leave the common category active after polling.
- Keep category selection and settling under the request lock. Absolute power
  commands, fan changes, and write readbacks use a fresh sample.
- Invalidate cached preferences or diagnostics before writing to their category
  so a failed or cancelled write cannot leave the old snapshot in use.

## [1.1.0] - 2026-11-19

### Changed

- Each client sends one request at a time and waits at least 100 ms after a read
  or 150 ms after a write or toggle before sending the next request. Polling
  cannot interleave with a command's requests.
- `async_set_power` returns a `PowerCommandOutcome` with the result and the
  power state read under the request lock.
- `async_set_power` no longer toggles in standby or alarm states, where the
  effect of the toggle is undocumented.
- `async_set_power` raises `PelletStovePowerOutcomeUnknownError` when the
  toggle was sent but its acknowledgement was lost or unreadable, and
  `PelletStoveRejectedError` (a `PelletStoveResponseError`) when the stove
  rejects a request.

## [1.0.0] - 2026-11-18

### Added

- Typed async register reads, validated writes, and power and fan controls.
- Immutable state snapshots, optional diagnostics, and specific exception types.
- Keep supported readings available when a power code, fan code, or Boolean
  reading is outside the usual range. Writes still validate their inputs.
- Block absolute power toggles for unknown power states and zero stale readings.

[1.4.0]: https://github.com/voluzi/aiopelletstove/tree/v1.4.0
[1.3.0]: https://github.com/voluzi/aiopelletstove/tree/v1.3.0
[1.2.0]: https://github.com/voluzi/aiopelletstove/tree/v1.2.0
[1.1.0]: https://github.com/voluzi/aiopelletstove/tree/v1.1.0
[1.0.0]: https://github.com/voluzi/aiopelletstove/tree/v1.0.0
