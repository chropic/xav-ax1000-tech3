# Stock v1.27 evidence: USB, session state, and projection

Baseline: `research/decoded/LSO1272/main_16.bin`, SHA-256
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.
Reproduce with `python3 scripts/check_aa_stack.py` (selected byte and branch
checks), `python3 scripts/trace_stock_aa.py` (session and projection fixtures),
`python3 scripts/trace_usb_lifecycle.py` (slot, registry, attach/detach role
fixtures), and `python3 scripts/trace_aa_session.py` (attach, session start,
ready/lost delivery on one core).

Method note: ARM PC-relative literal targets resolve at `addr+8`, not
`addr+4`; the scratch annotator `../tools/annotate.py` is fixed. All
literal-derived conclusions below were re-checked. The earlier session's
negative `0x200`/`0x201` producer result came from that bug and is superseded
by the verified producer chain in “Stock ready/lost producers”.

## USB: the manager slot is read on attach, not at host init

### The slot

- The stock USB task block at `0x2AA74`–`0x2AAAE` sets `0xB0FBF8` to 1 and
  calls the setter `0x7144` with `0x51364`, which stores it at `0xB0FAE0+0x38`
  (`0xB0FB18`). `0x2C5F0`–`0x2C8CA` is a second writer with the same value.
  The task path at `0x2A8C2`–`0x2A8C4` writes zero to the slot; these are the
  only three call sites of `0x7144`.
- The value `0xB0FB18` occurs once as a literal, at `0x77A6C`. It is read by
  `0x779CC` and `0x77A78`, both inside `0x779BC`. This closes the earlier
  “no consumer established” gap.
- `0x779BC` is called from the **attach** dispatcher `0x77AF4` at `0x77C0A`.
  That call requires the attached device identity not to be `0xAC05` (Apple in
  the image's byte order), a non-null `[ctx+0x10]` interface record, and the
  observed gate results. The slot survives a host reset; the registry does not.
- When invoked, the AA-slot paths in `0x779BC` remove the matching `FF/42` and
  `FF/FF` entries through `0x77022`, then call the slot with `blx`. `0x51364`
  therefore re-registers its `FF/FF` entry on attach instead of at host init.
  `0x779BC` returns zero without exposing whether the bind succeeded.
- The non-slot branches can add a state-dependent entry instead: `0x7F374`
  registers `FF/42`, and the `0x7B6E == 2` path (`0x12B90`) registers a
  different `FF/FF` handler through `0x12ACC`. A later AA-slot path clears the
  matching entry before rebinding, so these branches do not by themselves make
  the AA bind fail.

### Host init and the registry

- `0x76F6E` wipes the ten 16-byte entries at `0xB6CAE0`, sets `0x40152C` from
  the image's `-5` to `-4`, and clears other USB tables. `0x76FEE` inserts
  `(byte0, byte1, attach, detach, third)` into the first empty entry, returns
  `0x80000000` before init or when full, and does not deduplicate.
- Host init `0x756A2` runs from `0x757CC` in the IRQ path `0x75738` (state 8;
  handler pointer at `0x7598C`) and from `0x7588E` in the reset path `0x7581E`.
  Its registration order is:
  1. `0x76F6E` wipe and state `-4`;
  2. `0x78EE8` → `0x78F60`: hub, class `9/0`;
  3. if `[0x401528] == 1` (image value `1`; written by `0x758BA`) `0x7E01A`:
     audio `1/1`, `1/2`, `1/3` and HID `3/0`;
  4. if `[0xB0FB8C] == 1` `0x7BCC4`: CDC `2/0xD`. The field is written by
     `0x7880` at `0x7882` (image/RAM value `0`). The table row at `0x7C4B58`
     (also `0x7F1C9E`, `0x804BEC`) is property `0x7331` with handler Thumb
     `0x7881` → `0x7880`. The adjacent row at `0x7C4B50` is `0x732F` with a
     different handler (`0xF436`, type 2); the earlier `0x732F` → `0x7880`
     mapping was an off-by-one read. The row is a definition, not a value; no
     in-image default for `0x7331` was found and there are zero direct call
     sites for `0x7880`, so the value comes from the runtime
     property/settings path and production CDC state is not derivable from
     the image;
  5. if `[0xB0FB80] == 1` `0x7C182`: mode-gated setup path, no direct
     registry insert;
  6. `0x11F0F0`: mass storage `8/6`, `8/5`, `8/2`, `8/4`.
- With the mass-storage allocator initialized, the traced configuration leaves
  **nine** occupied slots. The CDC entry would occupy the tenth. The AA bind
  consumes one slot; if the table is already full it fails with `0x80000000`,
  `0x51364` returns that value, and `0x779BC` discards it. The attach scan then
  finds no `FF/FF` entry and never calls the AOAP attach handler. This is a
  demonstrated failure mode, not yet a proven production cause.
- `trace_usb_cases.py` runs stock host init `0x756A2` rather than manual
  registration: CDC guard 0 leaves 9 entries; guard 1 adds `02/0D` at slot 10.
  Stock reset `0x7581E` reaches `0x756A2` once, leaves 9 entries, removes AA,
  and retains `[0xB0FB18]=0x51364`; the next `0x779BC` rebinds. Stock IRQ
  `0x75738` state 8 reaches `0x756A2` once (9 or 10 with CDC). A phone-like
  fetch repeated twice on the same port binds twice, dispatches `0x5116C`
  twice, and keeps exactly one AA entry at slot 9. Empty descriptors and a
  header-only config return `0xFFFFFFFF` with `port+0x10=0` and no dispatch.
  Mass storage `08/06/50` reaches `0x5116C` once and rejects before `0xE569C`;
  Apple VID `AC05` enters no AA path. The CDC value is a fixture input, not
  proof of the unit's production value.

### Who reaches which callback

The three stored callbacks have distinct roles; the earlier label of `0x51284`
as an enumeration callback was wrong.

| Entry field | Address | Role | Dispatched from |
|---|---|---|---|
| `+4` | `0x5116C` | attach; calls AOAP `0xE569C` | `0x77AF4` at `0x77C54` / `0x77C7A` |
| `+8` | `0x51284` | detach; calls AOAP `0xE58EC` | `0x77D50` at `0x77DF8` / `0x77E1E` |
| `+0xC` | `0x5135C` | periodic/state callback, no-op | `0x76F98` at `0x76FDA` |

- `0x77AF4` is the attach path: `0x789D8` calls it at `0x78A88` after the
  device descriptor has been fetched or a control request completed. It calls
  `0x779BC` first, then scans the registry and calls `+4`.
- `0x77D50` is the configuration-change/detach path: `0x782DC` calls it at
  `0x78302`. Its special `FF/FF` gate (`0x77DD2`–`0x77DF6`) has the same
  non-Apple, task-state and `0x790F6` conditions, then calls `+8`.
- `0x5116C` checks `[0xB1EFC8]`, the configured byte at `ctx+4`, and
  `ctx+0xC`/`ctx+0x10`. With one interface it rejects mass storage
  `8/1/0x50` and `8/6/0x50`; a phone-like `6/1/1` or multi-interface
  configuration proceeds to `0xE569C(ctx, ctx+0x34)`. A zero result from
  `0xE569C` is a failure; a non-zero result is stored at `ctx+0x38` and returns
  success.

### The configuration path sets `port+0x10`

`0x7836A` fetches the device and configuration descriptors, then calls
`0x77072(port, config, 0, 0)` at `0x78676`. The parser walks the configuration
descriptor and, for interface 0 with alternate setting 0, stores the interface
descriptor pointer at `port+0x10` (`str r2, [r4, #0x10]` at `0x77128`). The
lifecycle fixture calls the stock parser with a synthetic header plus interface
and observes `port+0x10 = config+9`. A successful descriptor fetch therefore
sets the pointer before `0x789D8` calls `0x77AF4`; the null-interface skip is
not the first-attach blocker on that path.

`check_port_to_attach` now runs the whole join on one core: stock `0x789D8` →
`0x7836A` (device descriptor, config header, full config) → `0x77072` →
`0x77AF4` → `0x779BC` → `0x51364` → bind → registry scan → `0x5116C`.
Only the host-controller completion `0x7AC10` is synthetic: the hook fills the
request buffer from `wValue` and returns status 0. The fixture observes
`port+0x10` populated, bind result 0 at `0x513B0`, the AA entry inserted, and
`0x5116C` dispatched with the port. `trace_usb_cases.py` adds empty and
header-only descriptors, repeat fetch, and the full-registry case; descriptor
controller error status and reordered descriptors need hardware.

### The transport context

- `0x50E38` is called once from app init `0xD8F9C`. It allocates the 0x134-byte
  singleton at `[0xB1EFC8]`, initializes the sub-objects at `+0x6C`, `+0xEC`
  and `+0x110`, and registers through `0xD8C90`. It returns `-7` on allocation
  failure and `-1` on registration failure. No writer clears the singleton.
- `+0x64` is not a validity flag. `0x50C84` stores the pending technology from
  `+0x60` there at `0x50D9C`, waits on the `+0x110` object, and clears it at
  `0x50DC4` after `0x4C538`. `0x51284` also resets the `+0x110` object when
  `+0x64` is non-zero. `0x51364` performs the same reset before binding.
- A null `[0xB1EFC8]` does not stop the bind: `0x51364` reads the `+0x64`
  field from address `0x64` and then aims the reset at `0x110`. Any bind change
  before context creation must guard the pointer.

**Confidence:** high in the slot readers/writers, host-init order, registry
insertion and the attach/detach role split, because the fixtures run the stock
routines with synthetic state and stubbed boundaries. The configuration path
is now established. Unresolved: whether the CDC/mode-gated registrations run
before the first phone attach (occupancy is 9 or 10) and whether the phone
completes AOA and AA negotiation. Full-table bind failure is a verified
mechanism, not a verified production cause.

## Session start: the AA attach reaches SCC_attached and SCDM

- `0x50C84` waits on `ctx+0xEC` through `0x50E0`, then reads the AOAP state at
  `[ctx+0x38]`.
- **State 1** clears `+0x60`, loads the technology callback from `+0x5C` and
  calls it. The installed callback is `0x2BF8` (Thumb pointer `0x2BF9`, stored
  at `0x441C` and installed by `0x5140C`). It writes 4 to `[[0x3FEEC0]]` and
  calls `SCC_attached(3, record)` at `0x2C0A`.
- `0x4C2CC` calls the real `SCDM_handle_attach` (`0xE3CC4`) at `0x4C35C`.
  Tech 3 requires the record's bit 4 (`tst r0,#4` at `0xE3E48`); on success it
  records active technology 3 and returns 0 through `0x4C2CC`.
- The helper stores the callback return (3) at `+0x60` and calls
  `0xE53B0([ctx+0x34], 3)` at `0x50CF8`, which sends AOA `START`. On success it
  loops; the pending technology stays at `+0x60`.
- **State 4** builds a second record at `ctx+0x44` (flag 4, handle copy at
  `+0x58`, pointer at `+0x4C`) and calls `SCC_attached(pending, ctx+0x44)` at
  `0x50D58`. On success it moves `+0x60` to `+0x64`, waits at `0x50DAC`, then
  calls `SCC_detached(+0x64, ctx+0x44)` at `0x50DC0`. The detach is the
   teardown after that wait, not gated by a later `+0x38` read.
- **Static upstream transitions:** successful `0xE53B0` records tech 3 and
  state 2; USB detach logic `0xE58EC` advances 2 to 3; a supported accessory
  attach can write state 4 at `0xE5720` when the tech latch is nonzero.
  `0x5116C` copies the result to transport `ctx+0x38`. See
  [gate2-state.md](gate2-state.md) for the transfer and writer checkpoints.
- **Wired join (`trace_wired_attach.py`):** stock host init, the real
  `0x789D8` phone fetch, `0x5116C`/`0xE569C` state 1, the state-1 helper, the
  real `0xE53B0` AOA string/START transfers, `0x77D50`/`0x51284`/`0xE58EC`
  state 3, and a second `0x789D8` fetch with accessory descriptors all run on
  one core. The accessory fetch reaches `0x5116C` → `0xE569C` state 4 and
  records IN `0x81`/OUT `0x01`; the state-4 helper builds the second record,
  reaches `0x4C2CC`/`0xE3CC4`, waits on `ctx+0x110`, and calls `0x4C538`.
  Boundaries: host completions at `0x7AC10`/`0x7770E`, RTOS waits, logging/name
  lookups, AOA transfer-buffer allocation, the AOAP-init seeds (transport
  callback `0x2BF9`, record `[0x3FEEC0]`), and the interface index at `port+4`.
  The real enumeration path assigns it in `0x78A90` before `0x789D8`; the
  fixture writes it just before the attach dispatch. The AOA strings are stock image data: "Android", "Android
  Auto", "Android Auto", "1.0", empty. No phone.

- **Wired event-4 chain (identified, capped on connect callbacks):** `0xE3CC4(3, record)`
  stores tech 3 at SCDM `+0x30`, the record at `+0x5C`, and signals
  `+0x12C`; the SCDM task `0xE4F74` (created by `SCDM_init` `0xE3634`,
  running flag `+0x128`) tests the record's bit 2 and calls
  `0xD9778(record, SCDM)`. That calls `0x14007C(record, SCDM, 0xC97094)`,
  which looks up the **service owner keyed by the record word** in the
  table `[0xB7BC20]`/`0xB7BCA8` and then calls engine `+0x258`/`+0x250`.
  The registry writer is `0xD8C90` (16 entries, no dedupe); its only call
  site is `0x50F6C` in AOAP init `0x50E38`, registering key 4 with the AOAP
  callbacks `0xE652C` (validate) and `0xE6378` (bind, installs the AA
  transport vtable `0xE6158`/`0xE5ECC`/`0xE5CBC`/`0xE5B78`/`0x50E28`/
  `0x50E30`/`0xE5A80`). See [gate2-state.md](gate2-state.md) and
  `trace_aa_registry.py`.
- **SCC context use in `0xDAC18`:** `0x4C7EC` returns the fixed address
  `0xB1EBDC`, not a pointer. `0xDAC18` reads `[0xB1EC70]` (the `+0x94`
  field) as a nonzero gate and again as an object: count `[obj+0x28]`, table
  `[obj+0x2C]`, 0xC-byte rows. Each row calls
  `0x1416C4(engine, id, row, index)`, which stores an AA API extension at
  the static table `0xAFDC90` (id, row pointer, engine at `+0x1C`) and
  registers it through `0x13BA54`. `[0xB1EC8C]` (`+0xB0`) only gates the
  extra service 5/6 configuration. None of the callees write the engine
  connect callbacks `+0x250`/`+0x258`; a memory-write trace during
  `0xDAC18` shows only `+0x22C`. `trace_aa_engine.py` runs both the base
  case and the extension-row case.
  On success the task sets SCDM `+0x38` to the internal status record and
  sends SCC event 4 via `0x4A570(3,4,record)`; app `0x274A` routes event 4
  to `0x4C6C0` → `SCDM_start` `0xE47DC` → `0xDAC18`. The registry owner is
  solved (`trace_aa_registry.py`); the remaining blocker is the engine
  connect callbacks `+0x250`/`+0x258`, which no image code writes.
  `0xDAC18` itself runs to completion (`trace_aa_engine.py`).
- `scripts/trace_aa_session.py` runs five phases on one core. Phase 1 runs
  `0x5116C` with synthetic descriptors and a stubbed `GET_PROTOCOL` (`0xC0`/
  `0x33`) reply of version 1; it observes the handle `0xB7CE60` at `ctx+0x34`
  and state 1 at `ctx+0x38`. Phase 2 runs the state-1 pass with stock
  `0x50C84`, `0x2BF8`, `0x4C2CC` and `0xE3CC4`, stubbing only the RTOS
  wait/release, logging, name lookup and AOAP-enable boundaries: it observes
  `0x2BF8` → `SCC_attached(3, record)` → `SCDM_handle_attach(3, record)` →
  `AOAP enable(0xB7CE60, 3)`, with active technology 3. Phase 3 delivers
  event 4 to `0x274A` with tech 3 and observes the real `SCC_start(3)` →
  `SCDM_start(3)` → `0xDAC18` (AA start body stubbed). Phases 4–5 deliver the
  engine's real ready/lost events (below) to the same `0x274A` on the same
  core.

### Stock ready/lost producers

- **Ready `0x200`:** `0x1407AC` schedules `0x140D84` through `0x15E34C`
  at `0x1407CC` with delay argument `0xBB8` (3000 ms). The callback sets
  `r1=0x200` at `0x140D8C` (`e3a01f80`, a rotated immediate), calls `0xE4DF8`
  at `0x140D94`, and sets the engine's `+0x21C` flag.
- **Lost `0x201`:** `0x14069C` and `0x1406D8` test that flag. On the set
  branch they load `0x201` from `0x140950` and call `0xE4DF8` at `0x1406BC`
  and `0x14070C` respectively, then clear the flag and cancel the pending
  timer at `0xC97094+0x214`. `0x140680`–`0x140694` forwards `0x206`/`0x208`
  on the same path.
- **Delivery:** with its singleton present, `0xE4DF8` preserves `r1` and
  tail-calls `0x4A570` with tech 3 at `0xE4E68`. `0x4A570` puts the event
  at `+0xC` of a type-5 message, copies the attach record at `+0x1C`, and
  enqueues through `0x49FB8`. The SCC worker calls `0x4D4BC` at `0x4D410`,
  and the dispatcher invokes the app callback at `0x4D608`. App init supplies
  `0x274B` (Thumb pointer to `0x274A`) via config `+0x8C`; `0x4BF08` stores
  it at `0xB1EBCC+0x188`.
- **Verified on one core:** `trace_aa_session.py` phases 3–4 run
  `0x140D84` and `0x14069C`, the stock `0xE4DF8`/`0x4A570` builder, and the
  stock SCC worker case, and observe `0x274A` receiving `0x200`/`0x201`:
  ready sets `[0xB190AC+0x14]=1` and sends `0x82(1,1,0xF)`; lost clears the
  flag and sends `0x203(1,0,0)`. Only the message allocator/enqueue and queue
  send are stubbed.
- **State cases on one core:** `trace_aa_state.py` adds failed `GET_PROTOCOL`
  (state stays 0); a seeded state-4 pass (second record at `ctx+0x44`, second
  `SCC_attached`/`SCDM_handle_attach`, wait at `0x50DAC`, then
  `SCC_detached(3, ctx+0x44)`); event 4 with the `0xDAC18` body returning
  `-7` then `0`; a synthetic service envelope (selector 0, flags `0x0B`,
  command `00 03` at payload `+4`) driving
  `0x13F4D4 → 0x13BE48 → 0x138A84 → 0x1407AC` and registering timer
  `(0x140D84, 0xC97094, 0xBB8)`; duplicate ready/lost; pending-ready
  cancellation; post-ready teardown; and a seeded engine restart producing
  ready again. The state-4 branch here is seeded; the wired join that reaches
  it through both enumerations is `trace_wired_attach.py`. The start body is
  replaced in this fixture; `trace_aa_engine.py` runs the real `0xDAC18`.

Still open: the real command-3 producer that reaches `0x1407AC` (only call
site `0x138CC0`) in a wired session, whether the engine start
`0x140D60`/`0xDAF2C` runs once the connect callbacks are supplied, and whether
teardown reaches `0x14069C`/`0x1406D8` (call sites `0x1421A0`, `0xDA420`,
`0xDAB7C`, `0xDAF18`). The AA service notification
handler `0xDB284` (registered through `0x13BA54`) calls the engine events at
`0xDB0EC`/`0xDB120`.

The start-scheduling chain is now mapped: `0x1407AC` is called from
`0x138CC0` inside the app service message handler `0x138A84`; `0x138A84` is
called at `0x13BF08` by the AA service dispatcher `0x13BE48`, which is driven
by the service task loop at `0x13F4D4` (queue wait `0xD7734`). The dispatcher
accepts the synthetic service envelope above. The real producer of command 3
and whether `0xDB284` emits it on the wired path remain to be traced. See
[gate2-state.md](gate2-state.md).

## Session state: AA-ready sends an app message

`0x274A` dispatches on event and technology. With a mocked return from
`SCC_start`, tech 2 event 4 sets `[0xB190AC+0x70]` on success (`0x2948`); the
failure case leaves it clear from a clean fixture. Tech 3 event 4 calls
`SCC_start(3, …)` and leaves both checked flags clear in the pending fixture;
it records event 4 at `0x3FEEC4`. A separate same-core sequence confirms:

| Injected AA event | `[0xB190AC+0x14]` afterward | Call at `0x2BC6` |
|---|---|---|
| `4` with start success | 0 | None in the fixture |
| `0x200` (ready), repeated | 1, including after the repeat | `0x2D9E8(0x82, 1, 1, 0xF)` each time |
| `0x201` (lost), repeated | 0, including after the repeat | `0x2D9E8(0x203, 1, 0, 0)` each time |

The same-core trace runs `0x2D9E8` and `0x2CB76` to the mocked queue send
at `0x54C0`. It verifies a 16-byte record to queue object `0xB7A894` for each
ready/lost event, including the message ID and payload fields. With the
producers identified, `trace_aa_session.py` phases 3–4 deliver the real `0x200`
and `0x201` through the engine, SCC builder and worker to `0x274A` and observe
the same `0x82`/`0x203` sends; those events are no longer only injected. The
`0x82` branch at `0x43E14` belongs to a dispatcher that reads a byte opcode
from a packet buffer (`0x43C5E`); the common number doesn't establish that it
receives the app message. The queue receiver is now identified: `0xCAC82`
receives 16-byte records from `0xB7A810+0x84` (`0xB7A894`) through `0x2CBBC`
and dispatches on record byte `+4`. Value 1 calls `0xCABA8` and, when
`[[current]]+4 == 2`, `0xCB17A` forwards to `[[[current]+8]]+0x18C`; value 0
calls `0xCAA4C`, which matches the opcode against field `+4` of the 0x14-byte
table at `0x401CCC`. `trace_aa_queue.py` runs the real sender and receiver
dispatch and delivers the ready record unchanged to the synthetic current
window queue. The window handler and the join to the source-list model and its
selection handler are still open; see
[gate3-visibility.md](gate3-visibility.md).
`+0x70` has CarPlay-specific readers (`0x2ECA`, `0x34B54`);
identified `+0x14` readers (`0x2FFE6`, `0x30048`) concern camera/CarPlay borrow
or status. Neither the AA flag nor the `0x82` call has been tied to a
selectable AA source.

## Projection: stock callers exist; a request can be rejected or deferred

- `SCC_show_ui` (`0x4C7F4`, ARM) is called directly by Thumb `BLX`
  instructions, for example `0x359F6` (ID 4), `0x35A22` (ID 0), and `0x36C70`
  (ID 2). These refute the previous dead-code conclusion. The app paths
  still need to be exercised with tech 3 active.
- ID zero takes a special acceptance path. Nonzero requests must match
  `ctx+0x80/+0x84`, populated from `config+0x70/+0x74`. The app's default list
  comes from `0x27B6A0` (`0x3EA6`–`0x3EAE`; pointer and count at
  `0x4116`–`0x411C`) and is `[0, 2, 3, 4]`. The API calls `0xE32B0` for
  active technology, then routes tech 2 to `0xDDB9C` or tech 3 to `0xD9A60`.
  Technology ID, projected-UI ID, and app source ID are separate.
- `0xD9A60` checks `0xB7BE28+0x20 == 1` before proceeding; if `+0x18` is
  zero, it stores the requested ID at `+0x14` and returns. With both gates
  set, the stock code maps IDs 3 **and** 4 to the same `0x10001` resource and
  calls `0x13AEE0` twice, with `(0x10001, 1, 0)` and `(0x10001, 0, 0)`.
  The fixture runs the stock membership check, tech branch, gates and
  mapping; it injects the list/state and mocks logging, lock operations,
  active tech, the `0x4F7E8` policy result, and `0x13AEE0`. It checks an
  unregistered ID, an inactive session, a deferred request, and both IDs
  under accepting conditions.
- The real `0x13AEE0` checks a handle and scans a separate resource inventory
  (`0xB7BE28+4/+8`). The matched path builds a message and can enqueue via
  `0x13B8CC`. The resource inventory and the eventual window/ownership
  transition remain unproven. `0xDAC18` has no identified direct call to the
  app-message or resource handler; that says nothing about later callbacks
  or the existing app callers of `SCC_show_ui`.
- Gate 4 mapping: `SCC_show_ui` acquires mutex `[0xB1ED6C]` via `0x50E0` and
  releases through `0x254324` → `0x5100`; 14 call sites exist (IDs 4, 0, 2,
  and 3 at `0x35B90`). The ID-3 site is in `0x35888`, guarded by third
  argument 6 and `0x1DF2()==1`; its UI meaning is unproven. The resource queue
  path is `0x13AEE0` → `0x13B8CC` → `0x13F5E8` → queue `[0xC97094+8]` →
  worker `0x140C28`/`0xD7734` → `0x13F71C` → `0x13F548`, which loads callback
  object `ctx+0x278`, calls object `+4` with `ctx+0x27C`, then releases via
  `0x13E444`. The callback is initialized by `0x140214` → `0x14007C` →
  `0xD8D90(selector 3, owner key, &ctx+0x240/&ctx+0x238)`, which looks up
  registry `[0xB7BC20]` and invokes its vtable; the concrete owner/window is
  unresolved.
- Deferred state: `[0xB7BE28+0x20]` is set at `0x1403B0`, `+0x18` at
  `0x1421F0`, both reset at `0x140490`; `0xD9A60` records the pending ID at
  `+0x14`, and `0x1421F4`–`0x142224` reads/clears it to `-1` and dispatches
  `0x137124`. `trace_presentation_cases.py` runs the stock sender/worker/
  parser/callback call site with a synthetic FIFO item; it proves the queue
  handoff, not projection or a window. See
  [gate4-presentation.md](gate4-presentation.md).

**Confidence:** high in stock calls, ID membership, and the demonstrated
branches; unresolved on the native AA source predicate, selection, deferred
request consumption, and actual presentation. See the [handoff](../AGENTS.md)
for the next traces and the [experiment review](stage6-aa-gateway.md) for why
the two historical images are unsuitable.
