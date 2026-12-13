# Gate 4 — presentation and teardown

## Result

**Gate 4 is not closed; no firmware change is justified.** Stock contains a
tech-3 `SCC_show_ui` call behind a state predicate, and its resource-message
queue can be traced through a real worker to a callback registered through a
service vtable. The concrete service callback is not identified, so this does
not prove window acquisition, projection, window release, or sustained
video/audio/touch. Disconnect, interruption, and re-entry are not joined to
that callback path.

Baseline: `research/decoded/LSO1272/main_16.bin`  
SHA-256: `c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`

## Reproduction

```sh
sha256sum research/decoded/LSO1272/main_16.bin
python3 .scratch/gate4_presentation_cases.py
python3 scripts/check_aa_stack.py
python3 scripts/trace_usb_lifecycle.py
python3 scripts/trace_usb_cases.py
python3 scripts/trace_aa_session.py
python3 scripts/trace_aa_state.py
python3 scripts/trace_stock_aa.py
```

All commands passed. The new case runs stock queue dispatch code with synthetic
queue, task, callback, and message boundaries; it is not a boot or projection
test.

## Evidence

### UI request and routing

- `SCC_show_ui` at `0x4C7F4` acquires mutex `[0xB1ED6C]` at entry through
  `0x50E0` and releases it through `0x254324` → `0x5100`. It validates its
  argument against the registered ID list before routing. Depending on the
  current mode returned by `0xE32B0`, it calls `0xD9A60` for mode 3 or
  `0xDDB9C` for mode 2.
- A branch in handler `0x35888` checks its third argument equals 6 and
  `0x1DF2()` returns 1, then calls `SCC_show_ui(3)` at `0x35B90`. This joins
  one event-like input to a tech-3 request, but the input's UI meaning and its
  relationship to the Android Auto source row remain unproven. The existing
  `trace_stock_aa.py` fixture injects IDs `[0, 2, 3, 4]`; IDs 3 and 4 reach
  resource `0x10001` with the final resource handler mocked.
- A full direct-call scan found 14 `SCC_show_ui` call sites. Arguments are:
  `4` at `0x359F6`, `0x36508`, `0x36556`, `0x36572`, `0x365BA`, `0x365F8`,
  `0x3665A`; `0` at `0x35A22`, `0x361E4`; `2` at `0x35B0A`, `0x35B1C`,
  `0x36C70`, `0x37EC8`; and `3` at `0x35B90`. These are distinct helper
  arguments; they must not be conflated with source IDs or projected UI IDs.
- The tech-3 call is conditional on `0x1DF2`; nearby transition paths also
  check `0x1CFA`, `0x35E34`, and `[0xB190AC+0x14]`. These are state-dependent
  gates, but their complete policy meaning is not established here. In
  particular, they do not by themselves prove the driving restriction or
  camera-interruption behavior.

### Resource queue and callback boundary

- Resource lookup uses the inventory at `[0xB7BE28+4/+8]`. On a match,
  `0x13AEE0` builds a resource message and calls `0x13B8CC` → `0x13F5E8`.
  The latter sends through the queue at `[0xC97094+8]`. The inventory and
  queue are separate objects.
- The static request route continues from `SCC_show_ui` mode 3 to `0xD9A60`,
  then through resource lookup/posting at `0x13AEE0`. Thus the request and
  receiver queue are joined in stock control flow, but the existing projection
  fixture mocks the final resource handler and the new queue case seeds a
  message directly; neither executes that whole chain in one fixture.
- Task `0x140C28` receives from that same engine-context `+8` queue through
  `0xD7734`, dispatches messages through `0x13F71C`, and reaches
  `0x13F548`. That function loads a callback object from context `+0x278`,
  calls its function pointer at object `+4` with context `+0x27C` and the
  message payload, then invokes message cleanup `0x13E444`. The production
  callback target and its relationship to a window are unknown.
- The callback fields are initialized, not fixture-only guesses: context
  constructor `0x140214` calls `0x14007C`, which calls `0xD8D90` with selector
  3, a caller-provided owner key, and output slots `ctx+0x240/+0x238`.
  `0xD8D90` looks up that key in registry `[0xB7BC20]` via `0xD8BE4` and
  invokes the registry object's vtable. Only when `0x14007C` returns zero does
  `0x140214` install `ctx+0x240` at `+0x278` and the value from `+0x238` at
  `+0x27C`, then continue worker setup; a nonzero result frees the context.
  Thus the callback object/data layout is stock, but its concrete function and
  runtime owner are supplied indirectly. The registry entry and vtable
  implementation remain unresolved; no window operation is established.
- The worker uses a separate mutex at context `+0x60`. Its loop checks context
  state at `+0x5C` and `+0x22C`; on shutdown it drains queued messages, unlocks,
  and exits. `0x13E444` handles message/buffer cleanup; it is not joined to a
  window handle. This establishes queue/message handling, not window teardown.
- `.scratch/gate4_presentation_cases.py` exercises the stock sender
  `0x13F5E8`, worker `0x140C28`, parser `0x13F71C`, and callback call site with
  one synthetic FIFO item. It asserts the `ctx+8` queue handle, payload
  arguments, and shutdown path. Queue send/receive, mutex/task scheduling,
  payload, callback target, and `0x13E444` cleanup are synthetic; the resource
  producer and window path are not exercised.

### Deferred state and remaining lifecycle gap

- Deferred UI state is held separately at `[0xB7BE28]`: `+0x20` is set at
  `0x1403B0` and reset at `0x140490`; `+0x18` is set at `0x1421F0` and reset
  at `0x140490`. `0xD9A60` records a pending ID at `+0x14`; the worker reads
  and clears it to `-1` at `0x1421F4`–`0x142224`, then dispatches `0x137124`.
  This proves deferred request state, not ownership of a displayed window.
- The caller thread and outer lock ownership are unresolved. The inspected
  caller paths do not establish whether they already hold `[0xB1ED6C]`;
  several direct callers sit inside event handlers with many call references.
- Gate 2's ready/lost path produces AA events and updates the AA state field;
  its fixture also tests local teardown/reconnect. Those cases are not joined
  to the production callback, window release, or presentation re-entry.
  Camera interruption, driving restrictions, disconnect during a deferred
  presentation request, and return-to-projection remain untested.
- No stock-code path has been joined from the callback to the actual window
  acquisition/release or the sustained video, audio, and touch services.
  Offline execution cannot establish phone interoperability or hardware output.

## Next proof

Resolve the runtime owner key and vtable implementation selected by
`0xD8D90`, then trace the resulting `ctx+0x240` callback to window acquisition
and release. Join that path to the tech-3 request, the disconnect/lost event,
and the relevant video/audio/touch services. Establish caller thread and lock
ownership, then test interruption, deferred disconnect, and re-entry with
CarPlay and existing USB controls. Until those joins exist, the queue fixture
must not be read as proof of projection or clean teardown.
