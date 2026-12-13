# Status and gate board

Target: stock Sony XAV-AX1000 v1.27 (`LSO1272`), image
`research/decoded/LSO1272/main_16.bin`,
SHA-256 `c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.
Offline only; no flashing, device interaction, or USB traffic.

## Verdict

The offline investigation is complete to the extent the image allows. Stock
local routing is proven through the AOA handoff, the service registry, the
engine start body, and ready/lost delivery to the window queue. Every remaining
gap is supplied at runtime or by the phone. **No firmware change is justified.**

The reported symptom is a missing Android Auto source. It does not identify the
failing stage, and no local stock decision has been shown to fail.

## Gates

| Gate | Scope | Status | Evidence | Remaining |
|---|---|---|---|---|
| 1 | USB port setup → transport attach | Complete for offline inputs | `trace_usb_cases.py`, `trace_usb_lifecycle.py`, `trace_wired_cases.py`: host init, registry, fetch/parse, bind, reset/IRQ, repeat attach, late context, short descriptors, failed negotiation, detach/retry, non-AA controls | Production CDC value, `0x78A90` host caller, controller error status, reordered descriptors |
| 2 | Accessory negotiation, registry, engine | Proven through engine start; capped | `trace_wired_attach.py`: phone → AOA → state 4. `trace_aa_registry.py`: keyed registry and AOAP owner. `trace_aa_engine.py`: real `0xDAC18`. `trace_aa_session.py`/`trace_aa_state.py`: start/ready/lost. | Engine callbacks `+0x250`/`+0x258`, command-3 payload, phone reconnect |
| 3 | Source visibility and selection | Ready record reaches the window queue; capped | `trace_aa_queue.py`: sender → `0xCAC82` → `0xCABA8`/`0xCB17A`; `0xCAA4C` opcode table with synthetic entry; labels at `0x295A80` entries 12/13 | Window object/table at `0x401CCC`, source-row join, availability predicate, selection routing |
| 4 | Presentation and teardown | Queue and gates mapped; capped | `SCC_show_ui` lock/callers; `0x13AEE0` → `0x13B8CC` → worker `0x140C28` → `0x13F548`; deferred `+0x14` | Window owner callback, lock ownership, media/touch, interruption, deferred disconnect, re-entry |
| 5 | Earliest proven decision | Reviewed: no patch | [gate5-decision.md](gate5-decision.md) candidate matrix | No candidate meets the threshold; full registry is a mechanism, not a proven unit cause |

## Proven stock chain

1. Host init registers nine entries by default; CDC can fill the tenth.
2. Descriptor fetch/parse populates `port+0x10`, attach rebinds `FF/FF`, and
   `0x5116C` reaches AOAP `0xE569C`.
3. `GET_PROTOCOL` version 1 enters state 1; state-1 helper calls
   `SCC_attached(3)` and `SCDM_handle_attach(3)`.
4. Real AOA strings and `START` enter state 2; detach enters state 3; the
   accessory enumeration (`18D1:2Dxx`, FF/FF bulk) enters state 4 and builds the
   second SCC/SCDM record.
5. `0xD8C90` inserts registry entries; AOAP init `0x50F6C` registers key 4 with
   `0xE652C`/`0xE6378`; `0x14007C` passes the lookup.
6. SCDM task `0xE4F74` would send event 4 after `0x14007C`; event 4 drives
   `0x274A` → `0x4C6C0` → `0xE47DC` → `0xDAC18`.
7. The real `0xDAC18` registers services 1–10, configures 3–6, and consumes the
   SCC extension rows through `0x1416C4` → `0xAFDC90`.
8. Ready `0x200`/lost `0x201` are produced locally, forwarded by `0xE4DF8` →
   `0x4A570` → SCC worker to `0x274A`, which sends `0x82`/`0x203`.
9. `0xCAC82` receives the records and dispatches the ready/lost or opcode route
   to the current window queue. The window handler is runtime-supplied.

The method note matters: ARM PC-relative literals resolve at `addr+8`. An
earlier "no `0x200` producer" result came from a `+4` bug and is superseded.

## External inputs

| Input | State | Consequence |
|---|---|---|
| Engine callbacks `+0x250`/`+0x258` on `0xC97094` | No writer in the image or `0xDAC18` callee set | `0x14007C` stops with `AA USB No connect_fn` |
| `0x401CCC` window/opcode table and current object | Runtime; no writer found | Source row, handler, and selection cannot be joined |
| Command-3 payload | Phone/AA protocol | Dispatcher/timer branch proven only with a synthetic envelope |
| CDC property `0x7331` | Runtime settings; row is a handler definition, no value | Registry occupancy is 9 or 10 on the unit |
| `0x78A90` caller | Indirect host event | `port+4` is supplied by the fixture |
| Controller errors, descriptors, phone negotiation, media/touch | Hardware | Cannot be proven offline |

## Next evidence

1. **Phone-side `adb logcat`** during a real connection: did Android Auto see the
   head unit, enter accessory mode, and receive `START`?
2. **Passive USB 2.0 HS capture** between phone and head unit: descriptors, AOA
   requests, re-enumeration as `18D1:2Dxx`, bulk traffic, and the first stop.
3. **Then compare** clean stock and the smallest candidate on identical inputs.
   Require attach → ready → select → project → unplug → reconnect, plus CarPlay
   and existing USB controls.

See [hardware/usb-capture.md](hardware/usb-capture.md) for equipment and
capture points.

## Fixtures

All twelve pass against the stock hash:

```sh
./scripts/run_fixtures.sh
```

`check_aa_stack`, `trace_usb_lifecycle`, `trace_usb_cases`,
`trace_aa_session`, `trace_aa_state`, `trace_wired_attach`,
`trace_wired_cases`, `trace_aa_registry`, `trace_aa_engine`,
`trace_aa_queue`, `trace_presentation_cases`, `trace_stock_aa`.

They are local stock-code fixtures, not phone or hardware validation. Each
fixture's docstring and [scripts/README.md](../scripts/README.md) state its
mocked boundaries. Detailed gate records remain in
[gate1-usb.md](gate1-usb.md), [gate2-state.md](gate2-state.md),
[gate3-visibility.md](gate3-visibility.md), and
[gate4-presentation.md](gate4-presentation.md).
