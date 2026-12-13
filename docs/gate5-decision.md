# Gate 5 — earliest-proven-decision review

## Decision

**No missing production decision is proven by the current record, so no patch is
recommended.** The fixtures prove several local stock paths under synthetic
inputs, but do not yet join wired enumeration to a selectable and displayed AA
source. A demonstrated failure mechanism is not evidence that it occurs on the
reported unit; directly injecting an event is not evidence that the wired path
produces it.

Baseline: `research/decoded/LSO1272/main_16.bin`,
SHA-256 `c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.
[status.md](status.md) lists the current checks and execution order. The
archived `emulate_aa_bind.py` runs for both
images, `emulate_aa_ui.py`, and `trace_stock_aa.py --full` also passed; those
results validate their mock contracts, not the historical patches as firmware.

## Candidate decision matrix

“Falsify” below means falsify the candidate as the missing cause, not prove
every behavior of a real phone.

| Candidate | What would prove it | What would falsify it | Evidence on record | Earliest change **if proved** |
|---|---|---|---|---|
| **Attach / rebind** | On the normal first attach or reset/reconnect, show the manager slot/context/gates at `0x779BC`, then identify the first failed decision: bind not attempted, bind returns failure, entry absent, or attach callback not dispatched. Include real registry occupancy and both first-init/reset ordering. | Repeat the stock fetch → attach → rebind sequence across first init, reset, and reconnect; see exactly one AA entry and `0x5116C` dispatch each time. | `trace_usb_lifecycle.py` joins `0x789D8 → 0x7836A/0x77072 → 0x77AF4 → 0x779BC → 0x51364 → 0x5116C`; it supplies host-controller completions and bypasses selected dispatch/mode gates. Reset clears the registry but leaves the manager slot; the next attach rebinds. Descriptor failure/order, first-init ordering, late context, and repeat attach are not covered. | Correct the earliest observed slot/context/init/rebind decision. Do not add a second unconditional bind path. Preserve registration order, reset behavior, successful bind observation, and duplicate avoidance. |
| **Full registry** | At the phone attach, show all ten entries occupied before the AA bind, identify the entries and their registration path, observe `0x513B0` return `0x80000000`, and then show no AA entry/dispatch. | Show fewer than ten entries at the actual bind and a successful return plus AA dispatch under the same boot/reset conditions. | Nine default entries are established; CDC can fill slot ten. The fixture explicitly fills the tenth slot and proves bind then fails silently: `0x779BC` still returns zero. Full occupancy on the unit is explicitly unproven. | Change only the responsible optional/duplicate registration decision or ordering once its owner is identified. Do not enlarge or bypass the fixed registry without proof and USB-control coverage. |
| **Config pointer** | With the actual fetched configuration, show the valid interface-0/alternate-0 descriptor fails to populate `port+0x10` before `0x77AF4`, or show descriptor ordering/failure makes the normal attach path pass a null interface. | On the actual descriptor path, observe the expected interface pointer before dispatch and successful attach handling. | `0x77072` writes `port+0x10`; the stock parser test and full happy-path join observe it populated before `0x77AF4`. Descriptor failure and ordering cases remain open. | Fix the earliest parser/fetch condition demonstrated to omit a valid interface. Do not patch the downstream null check to conceal a bad input path. |
| **AOA negotiation** | In a connected sequence, show the request/reply at `0xE569C` or AOA `START` at `0xE53B0` fails or returns an unexpected protocol/state, and trace that failure to absent session readiness. Preserve actual request order and return values. | Reach state 1 through `GET_PROTOCOL`, call the real tech/SCC/SCDM attach path, accept `START`, and continue into the actual wired service start without forcing a later state/event. | The fixture records `GET_PROTOCOL(0xC0, 0x33)` but supplies version 1; it stubs `0xE53B0` as accepted. State 1, active tech 3, and the AOA START call are locally verified. Phone replies and a full negotiated session are not. | No firmware change is indicated by a phone-side or protocol-boundary failure alone. Only change a local decision if the trace proves stock rejects a valid response. |
| **State-4 re-enumeration** | Drive accessory-mode re-enumeration through the USB fetch/dispatch path; show the resulting state-4 transition, second attach record, and exact failed decision (including wait/cancellation ordering). | Reach state 4 through that path, accept the second `SCC_attached`, and observe the expected wait/detach behavior without stale pending state. | `trace_wired_attach.py` now drives stock host init, the phone fetch to state 1, real AOA strings/START to state 2, detach to state 3, and an accessory fetch to state 4 with endpoint discovery, then the second record and detach. It supplies host completions, the interface index at `port+4` (real assignment `0x78A90` not run), and AOAP-init seeds; no phone. | Fix only the state/dispatch edge shown to fail. Do not set state 4 or synthesize the second attach as a substitute for reachability. |
| **Start scheduling** | Trace the wired AA service notification/message from its producer through `0x13F4D4 → 0x13BE48 → 0x138A84 → 0x138CC0` and show the correct start branch is absent, dropped, or misrouted; include its message ID and queue result. | Show the wired producer submits the selecting message and stock reaches `0x1407AC`/the engine start path exactly as expected. | The dispatcher/task chain is mapped. The event-4 producer is the SCDM task `0xE4F74`; its gate `0x14007C` passes the solved registry (`trace_aa_registry.py`) and stops at the externally supplied engine connect callbacks `+0x250`/`+0x258`. The real `0xDAC18` body runs (`trace_aa_engine.py`); command-3 producer and payload remain phone-side. | Correct the first proven message predicate/dispatch/queue decision, not the engine or UI as a workaround. |
| **Ready/lost delivery** | From a reached wired engine start, show the locally scheduled ready callback fails to run or the resulting `0x200`/`0x201` is dropped before the real callback/consumer. Record timer registration, cancellation, queue send, and receiver. | Start through the wired path, let the registered timer callback produce ready, deliver it through the SCC worker to `0x274A`, then deliver lost and observe both real app-side handlers. | Stock producers (`0x140D84`, `0x14069C`/`0x1406D8`) and forwarding through `0xE4DF8`, `0x4A570`, SCC worker, and `0x274A` are locally exercised. `trace_aa_queue.py` runs the real receiver dispatch to the current window queue; the current object/handler is synthetic. Reachability from wired engine start remains gated by the engine connect callbacks. | Fix the first observed lost timer/event/queue decision. Do not add or force a ready event. |
| **Source visibility** | Deliver the locally produced ready message through the actual receiver and show the source model/menu does not add or enable AA, or that the actual availability predicate/label/model condition rejects it. Show lost through the same receiver fails to disable/remove it. | Observe ready enabling a correctly labeled AA source and lost disabling/removing it, with availability and driving gates respected. | `0x274A` sends `0x82`/`0x203` through `0xB7A894`; `trace_aa_queue.py` runs the real `0xCAC82` receiver dispatch to the current window queue. The `0x401CCC` window handler and source-row mapping are runtime-supplied. The UI list includes IDs `[0,2,3,4]`; that does not prove a menu entry. | Change only the proven source availability/model decision, once its owner and condition are identified. |
| **Selection routing** | Select the actual AA menu item through the UI event path and show it fails to route to tech 3/the correct projection action or confuses source ID, tech ID, and projected-UI ID. | Show a user selection of the visible AA source reaches stock `SCC_show_ui`/the tech-3 route with the correct IDs and action. | `SCC_show_ui` routes active tech 3 to `0xD9A60`; direct UI fixtures test membership/gates and IDs 3/4. They call the API directly and do not exercise a source-selection event. | Fix the first failed selection handler/ID mapping. Do not auto-open UI on ready and call that selection. |
| **Presentation / window** | From a real AA selection, show the real resource inventory/queue or window owner rejects/misroutes the resource, or that a gate/deferred request prevents presentation under valid conditions. Trace window acquire/release and the video/audio/touch owner. | Show the selected AA ID reaches the correct real resource, window ownership is AA, and projection is displayed under allowed conditions; verify camera/driving interruption and return. | `0xD9A60` checks `+0x20`, defers via `+0x14` when `+0x18` is zero, and maps IDs 3/4 to resource `0x10001`. `0x13AEE0` and policy/lock/active-tech boundaries are mocked in the fixture; resource inventory and actual window transition remain unproven. | Change only the exact failing resource/gate/window decision. Preserve ownership, callbacks, and driving/camera restrictions. |
| **Teardown / reconnect** | Disconnect while ready, projected, or deferred; show a local path leaves source enabled, timer/event pending, window owned, lock held, or stale AA state that breaks reconnect. | Run disconnect and reconnect through real detach/lost/queue/window paths; verify source removal, timer cancellation, released ownership, no duplicates, and a fresh ready/select sequence. | `0x77D50 → 0x51284` detach dispatch is verified; state-4 local code detaches after its wait; engine lost clears AA `+0x14` and submits `0x203`. App-side cleanup, deferred-request cancellation, window release, and reconnect are not joined. | Fix only the first missing cleanup/ownership transition observed; retain reset and re-entry semantics. |

## Rejected stage-6 images and live-code hazards

The archived images are not patch bases:

| Artifact | Observed image changes | Relevant hazard |
|---|---|---|
| `research/poc/main_aabind.bin` / `LSO1272_aabind.FIR` | 30 changed main-image bytes: the Thumb call at `0x756E4` is redirected to a stub placed at `0x4C7F4`, and that address plus following bytes replace the stock entry. FIR SHA-256: `cb2194f513ba8797c2e9cd0d0f2cc9cd5c017af69015f6e141a8767719629f28`. | `0x4C7F4` is the live ARM entry of `SCC_show_ui`, not a cave. |
| `research/poc/main_aafull.bin` / `LSO1272_aafull.FIR` | 49 changed main-image bytes: all the bind changes plus a redirect at `0x2BA0` and a Thumb stub at `0x4C820`. FIR SHA-256: `3669481a34973844de8867853078510a56e4f03527237e9b5fe9d81ce76c1651`. | `0x4C820` is inside the same live `SCC_show_ui` function. The ready-time direct `0xD9A60(3,0)` call bypasses SCC membership, active-tech dispatch, and mutex handling; it is not a source-selection test. |

The call-site hazard is confirmed from stock bytes: Thumb `BLX` at `0x359F6`,
`0x35A22`, and `0x36C70` all target ARM address `0x4C7F4` (IDs 4, 0, and 2
respectively). Replacing that ARM entry with Thumb instructions breaks the
existing interworking contract. Keep ARM/Thumb state, entry alignment, `BL` vs
`BLX`, pointer low-bit tags, argument/return ABI, stack discipline, and
callee-saved registers intact. A patch must not clobber code merely because it
looks like padding.

The other tempting cave is also live: ARM instruction `0x31C` (`e5815000`)
falls through to `0x320`, despite the NOP-looking bytes there. The
`custom-app` mode in `build_tampered_fir.py` uses that address as a historical
experiment cave; it is not safe patch space. The same builder explicitly labels
`0x4C7F4` as the live SCC entry and its aa-bind/aa-full modes as historical.

The emulator coverage is intentionally narrow:

- `emulate_aa_bind.py` enters `0x4C7F4` in Thumb mode and stubs both `0x76F6E`
  and `0x51364`; it checks null/non-null context call order, zero return, and
  `r4`. It does not execute the real registry/bind or test ARM callers.
- `emulate_aa_ui.py` enters the `0x4C820` stub in Thumb mode and replaces
  `0x7ED4` and `0xD9A60` with return stubs; it checks call order, arguments,
  and `r4`, not resource delivery or a displayed window.
- `trace_stock_aa.py --full` checks the patched ready wrapper with mocked
  callees. Its passing result does not make either image safe or establish
  visible UI.

## Same-fixture comparison harness plan

Do not implement a firmware modification as part of this gate. Once a candidate
decision has independent evidence, run stock and the candidate image from
identical fresh Unicorn memory/state snapshots and compare a single wired
sequence. Keep the candidate diff limited to the decision under test.

1. **USB init and attach:** execute stock init/registration and the real
   `0x789D8` descriptor-fetch/parser/attach/rebind route. Supply synthetic host
   transfer completions only at `0x7AC10`; do not call `0x5116C` directly.
   Check `port+0x10 == config+9`, the manager slot is `0x51364`, bind result
   at `0x513B0` is zero, exactly one `FF/FF` entry contains callbacks
   `0x5116C/0x51284/0x5135C`, and the actual `0x5116C` dispatch occurs.
   Repeat with CDC guard off and on, reset, late/null transport context, and a
   repeated attach; report occupied slot identities, not just a count.
   Provide the interface index at `port+4` before the attach dispatch; without
   it `0x5116C` rejects and the fetch join only proves
   dispatch, not attach.
2. **AOA and accessory re-enumeration:** allow real `0x5116C`,
   `0xE569C`, `0x50C84`, `0x2BF8`, SCC/SCDM attach, and `0xE53B0` logic to run.
   Mock only the defined GET_PROTOCOL/START USB replies and host transfer
   completion. Assert GET_PROTOCOL request `0xC0/0x33`, expected state 1,
   handle `0xB7CE60`, record flag 4, active tech 3, and accepted AOA START.
   Drive the later accessory-mode enumeration through the same fetch/dispatch
   path; do not write state 4 or invoke the second attach by hand. Assert the
   second attach result and its wait/detach/cancel outcome.
3. **Start and locally produced ready/lost:** after tracing the real wired
   message ID/producer, deliver that message through `0x13F4D4`,
   `0x13BE48`, and `0x138A84`; do not inject event 4 into `0x274A`. Execute the
   real AA engine start. A deterministic RTOS/timer shim may advance time and
   run a callback that stock actually registered, but must not inject `0x200`
   or `0x201`. Assert the timer is registered/cancelled as expected, real
   `0x140D84` produces ready, and the real worker delivers it to the app
   consumer; then do the equivalent for lost.
4. **Visibility and selection:** preserve the real app queue and receiver.
   Assert ready makes the stock AA source visible/enabled with the correct
   label and availability; lost disables/removes it. Derive its source ID from
   the actual row descriptor. Select that entry through
   its real UI event path. Assert the selected source ID, technology 3, and
   projected-UI ID remain distinct and the real path reaches the correct
   resource/window owner. A call hook at `0x13AEE0` alone is insufficient.
5. **Teardown/reconnect and controls:** disconnect once while projected and
   once while a request is deferred. Assert no pending timer/request, source
   disabled/removed, window/reference released, locks/ownership balanced, and
   reconnect creates one AA entry/source and can become selectable again.
   Repeat matching stock/candidate controls for CarPlay (tech 2 and `+0x70`)
   and existing USB classes. Preserve the Apple VID `AC05` exclusion and
   mass-storage behavior (the stock AA callback can be reached but rejects
   before negotiation). Retain driving/camera gates and return-to-projection checks.

The comparison must capture per-stage event/call order, bind result and registry
contents, queue identity/payload, source model state, selected IDs, resource
message/owner, timer state, and teardown state. A fixture that stubs the
receiver, source model, resource inventory, or window transition cannot claim
the corresponding gate passed.

## Fixture inputs and mocked boundaries to record

Record these with every comparison run so a pass cannot be mistaken for phone
or hardware interoperability:

- **Image/runtime:** stock SHA above; linked at address 0; big-endian ARM/Thumb;
  exact candidate diff/hash; Unicorn version; initial RAM snapshot and run
  order. Keep each case isolated so a previous run cannot leave registry or SCC
  state behind.
- **USB lifecycle inputs:** synthetic device descriptor bytes
  `1201000200000040d118e74e000000010001`; configuration bytes
  `0902200001010080320904000002060101000705810240000007050202400000`;
  request order `0x0100, 0x0200, 0x0200`; synthetic completion behavior at
  `0x7AC10` (copy matching descriptor, set actual length, status zero). The
  direct parser fixture additionally uses header/interface bytes
  `090220000101008032090400000006010100`. Record phone-like interface
  class/subclass/protocol `06/01/01`, alternate setting, VID/PID, attached
  state, every forced dispatch gate, initial registry entries, and CDC guard
  value. The current lifecycle fixtures use fake port/context/buffer addresses
  `0xD50000`, `0xD10000`, `0xD70000`/`0xD72000` and `0xD60000`. They replace
  logging/reset helpers `0xE0840`/`0x254324` and gate helpers
  `0x7909C`, `0x7E076`, `0x790F6`, `0x7C02A`, `0x7D5C0`; the full fetch path
  additionally bypasses `0x7886`, `0x7892`, `0x77AB6`, and `0x7916E`.
  Dispatch-role fixtures return synthetic success from `0xE569C` and
  `0xE58EC`. Record these stubs rather than describing the whole path as
  unmocked.
- **AOA/session inputs:** the session fixture uses synthetic descriptor IDs
  (`DEV+8 = e8 04`, `DEV+10 = 11 22`), one `06/01/01` interface, and a
  synthetic GET_PROTOCOL version-1 response at `0x7770E` (replacement bytes
  `2001700820004770`). It accepts
  `0xE53B0`/AOA START, seeds the transport singleton, attach record, SCDM,
  status callback `0x274B`, builder gate, and SCDM status context, and manually
  delivers event 4. The start body `0xDAC18` is replaced with a success return.
  RTOS wait/release boundaries `0x50E0`/`0x5100`, logging `0xE0840`, helper
  lookups `0xD8AF0`, `0xD64F4`, `0xD6578`, `0xE0AA4`, `0xE0938`, `0xE4484`,
  allocator/enqueue `0xD6E28`/`0x49FB8`, byte-dump/replay `0x48DC4`/`0x7ED4`,
  and app send `0x2D9E8` are stubbed. Document every seeded field/address and
  any attempt to drive state 4.
- **Ready/lost fixture inputs:** current code runs `0x140D84` and `0x14069C`
  directly with synthetic engine/SCDM contexts and status record/data. It
  uses the mocks listed for the session fixture, directly calls the timer
  callback/lost path (it does not prove timer registration or scheduling), and
  captures the final app-send arguments. The captured app payloads are ready
  `(0x82,1,1,0xF)` and lost `(0x203,1,0,0)` to queue variable `0xB7A894`.
  Record which of these are retained in the eventual end-to-end fixture;
  queue delivery and the consumer must not be mocked if visibility is asserted.
- **UI fixture inputs:** stock UI list `[0,2,3,4]`, direct IDs tested (unlisted
  ID 1 and listed IDs 3/4), active-tech result 3, policy result 1, UI gates
  `+0x18/+0x20`, and the deferred `+0x14` value. The current fixture mocks
  logging (`0xE0840`), lock/wait helpers (`0x254324`/`0x50E0`), active tech
  (`0xE32B0`), policy (`0x4F7E8`), resource post (`0x13AEE0`), SCC start
  (`0x4C6C0`), and Thumb helper/send entries (`0x7F86`, `0x525A`, `0x7ED4`,
  `0x2D9E8`, plus `0x54C0` for the queue send). The full historical-wrapper
  test also stubs `0xD9A60`. It proves only branch selection and arguments.
  Its status cases directly exercise tech-2 event 4 success/failure and
  tech-3 event 4 success/failure; the queue case directly sends
  `(3,4),(3,0x200),(3,0x200),(3,0x201),(3,0x201)`. Record resource inventory
  and window-state inputs once those paths are traced.
- **Historical emulator inputs:** bind emulation seeds context as null and
  `0x9000`, `r4=0x1234`, and stubs `0x76F6E`/`0x51364`; UI emulation seeds
  `r0=0xE4E1C0`, `r4=0x1234`, and stubs `0x7ED4`/`0xD9A60`. These are isolated
  stub-call checks. `check_aa_stack.py` has no runtime mock boundary; it checks
  selected stock bytes, strings, and branch targets only.
- **Controls:** record SCC start return values used in tests (0 and `-7`),
  `+0x70`/`+0x14` initial values, Apple/mass-storage descriptors, host reset
  point, repeat count, timer delay (`0xBB8`), and whether the test uses event
  injection. The gate harness must label any injected state/event as a stub
  boundary, not as reachability evidence.

## Ranked recommendation and no-patch list

1. **Best early mechanism to observe, not a proven cause: full registry.**
   The failure and silent return are concrete; actual unit occupancy is
   unknown. First capture occupancy and bind result at the normal attach.
2. **Currently demonstrated working paths for their fixture inputs: config
   pointer and attach/rebind happy path.** They are not justified patch targets;
   edge cases remain open.
3. **Upstream joins still open: start scheduling and the engine connect
   callbacks.** `trace_wired_attach.py` now joins both enumerations through
   state 4. `trace_aa_state.py` covers the synthetic command-3 dispatcher/timer
   branch; its producer and the `+0x250`/`+0x258` supplier are external.
4. **Locally working ready/lost forwarding.** The app receiver dispatch is
   proven; the window object and delivery to the actual source model are still
   runtime-supplied.
5. **Downstream unproven: source visibility, selection, presentation/window,
   teardown/reconnect.** Do not infer a source or window bug from the existing
   mocked `0x13AEE0` calls or from an injected `0x82`/`0x200`.

**Do not patch yet:** bind/init/rebind; registry capacity or registration
priority; config parsing; AOA protocol handling; state-4 logic; service start
message routing; ready/lost producers or consumers; source predicates/menu
handlers; selection routing; `SCC_show_ui`/`0xD9A60` presentation; window
ownership; teardown. In particular, do not reuse `0x4C7F4`, `0x4C820`, or
`0x320` as caves. No single candidate currently meets the “earliest proven
missing decision” threshold, so there is no patch shape or firmware image to
build at this gate.
