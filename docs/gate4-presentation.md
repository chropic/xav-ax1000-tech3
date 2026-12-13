# Gate 4 — presentation and teardown

## Result

Gate 4 is capped. Stock contains a tech-3 `SCC_show_ui` call behind a state
predicate, and the resource-message queue can be traced through a real worker to
a callback registered through a service vtable. The concrete service callback,
window owner, and media/touch path are runtime-supplied. No firmware change is
justified.

Baseline: `research/decoded/LSO1272/main_16.bin`, SHA-256
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.

## UI request and routing

- `SCC_show_ui` at `0x4C7F4` (ARM) acquires mutex `[0xB1ED6C]` through `0x50E0`
  and releases through `0x254324` → `0x5100`. It validates its argument against
  the registered ID list, then routes tech 3 to `0xD9A60` or tech 2 to
  `0xDDB9C` based on `0xE32B0`.
- A branch in handler `0x35888` checks its third argument equals 6 and
  `0x1DF2() == 1`, then calls `SCC_show_ui(3)` at `0x35B90`. This joins one
  event-like input to a tech-3 request, but its UI meaning and relation to the
  AA source row are unproven.
- A direct-call scan found 14 `SCC_show_ui` sites: argument `4` at `0x359F6`,
  `0x36508`, `0x36556`, `0x36572`, `0x365BA`, `0x365F8`, `0x3665A`; `0` at
  `0x35A22`, `0x361E4`; `2` at `0x35B0A`, `0x35B1C`, `0x36C70`, `0x37EC8`; and
  `3` at `0x35B90`. These are helper arguments, not source or projected-UI IDs.
- The tech-3 call is conditional on `0x1DF2`; nearby transitions check
  `0x1CFA`, `0x35E34`, and `[0xB190AC+0x14]`. The complete driving/camera policy
  is not established.

## Resource queue and callback

- Resource lookup uses the inventory at `[0xB7BE28+4/+8]`. On a match,
  `0x13AEE0` builds a resource message and calls `0x13B8CC` → `0x13F5E8`, which
  sends through the queue at `[0xC97094+8]`. Inventory and queue are separate
  objects.
- Task `0x140C28` receives from that queue through `0xD7734`, dispatches through
  `0x13F71C`, and reaches `0x13F548`. That function loads a callback object from
  context `+0x278`, calls object `+4` with context `+0x27C` and the payload, then
  cleans up via `0x13E444`. The production callback target and its relation to a
  window are unknown.
- The callback fields are initialized by stock code, not fixture guesses:
  constructor `0x140214` calls `0x14007C`, which calls
  `0xD8D90(selector 3, owner key, &ctx+0x240/&ctx+0x238)`. On success,
  `0x140214` installs `ctx+0x240` at `+0x278` and the value from `+0x238` at
  `+0x27C`, then continues worker setup; on failure it frees the context.
- The registry itself is solved: `0xD8C90` inserts, `0x50F6C` registers key 4
  with `0xE652C`/`0xE6378`, and `0xD8BE4`/`0xD8D90` look it up
  (`trace_aa_registry.py`). `0x14007C` also needs engine `+0x250`/`+0x258`; that
  externally supplied connect path, not the registry, is the shared blocker for
  engine start and this presentation callback.
- The worker uses a separate mutex at context `+0x60`. Its loop checks `+0x5C`
  and `+0x22C`; on shutdown it drains messages, unlocks, and exits. `0x13E444`
  handles message/buffer cleanup; it is not joined to a window handle.
- `trace_presentation_cases.py` runs the stock sender `0x13F5E8`, worker
  `0x140C28`, parser `0x13F71C`, and callback call site with one synthetic FIFO
  item. It asserts the `ctx+8` queue handle, payload arguments, and shutdown
  path. Queue send/receive, mutex/task scheduling, payload, callback target, and
  cleanup are synthetic; the resource producer and window path are not
  exercised.

## Deferred state and teardown

- Deferred UI state lives at `[0xB7BE28]`: `+0x20` is set at `0x1403B0` and
  reset at `0x140490`; `+0x18` is set at `0x1421F0` and reset at `0x140490`.
  `0xD9A60` records a pending ID at `+0x14`; the worker reads/clears it to `-1`
  at `0x1421F4`–`0x142224`, then dispatches `0x137124`.
- `0xD9A60` maps tech-3 IDs 3 and 4 to resource `0x10001` and calls `0x13AEE0`
  twice, with `(0x10001, 1, 0)` and `(0x10001, 0, 0)`. This is stock mapping
  under injected list/state; it is not proof of a displayed window.
- The caller thread and outer lock ownership are unresolved. The inspected
  callers do not establish whether they already hold `[0xB1ED6C]`.
- Gate 2's ready/lost and local teardown/restart cases are not joined to the
  production callback, window release, or presentation re-entry. Camera
  interruption, driving restrictions, disconnect while deferred, and return to
  projection remain untested.

## Next proof

Resolve the runtime owner key and vtable selected by `0xD8D90`, then trace the
resulting `ctx+0x240` callback to window acquisition and release. Join it to the
tech-3 request, lost/disconnect, and video/audio/touch. Establish caller thread
and lock ownership, then test interruption, deferred disconnect, and re-entry
with CarPlay and existing USB controls.

Until those joins exist, the queue fixture must not be read as proof of
projection or clean teardown.
