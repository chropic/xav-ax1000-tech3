# Wired Android Auto on the Sony XAV-AX1000

Offline reverse engineering of stock XAV-AX1000 firmware v1.27 (`LSO1272`).
The goal is a compatible phone connected by USB that negotiates Android Auto,
appears as a selectable source, projects video/audio/touch, and disconnects and
reconnects cleanly without disturbing CarPlay or existing USB sources.

The reported unit shows a missing Android Auto source. This repository maps the
stock firmware path far enough to say where the failure can and cannot be:
**local stock routing is proven through the accessory handoff, service registry,
engine start, and ready/lost delivery to the window queue. Every remaining gap
is supplied at runtime by the phone or the unit, so no firmware patch is
justified.**

## Result at a glance

| Question | Answer |
|---|---|
| Does v1.27 contain the AA path? | Yes: AOA transport, tech 3, SCDM start, engine, ready/lost. |
| Does stock reach a selectable source offline? | Not provable from the image alone. |
| Is a local stock decision demonstrably wrong? | No. |
| Is a firmware patch justified? | No. A patch would be a guess. |
| What would unlock the next step? | Phone-side AA logs and/or a passive USB 2.0 HS capture. |

The full evidence record is [docs/stock-trace.md](docs/stock-trace.md); the gate
board is [docs/status.md](docs/status.md); the agent handoff is
[AGENTS.md](AGENTS.md).

## What is proven

- **USB host and attach:** stock init/registry, descriptor fetch/parse, bind,
  AOAP attach, reset/IRQ, repeat attach, late context, short descriptors,
  failed negotiation, detach/retry, and non-AA controls.
- **Both enumerations on one core:** phone → `GET_PROTOCOL` state 1 → real AOA
  strings/`START` → state 2 → detach state 3 → accessory enumeration
  (`18D1:2Dxx`, FF/FF bulk) → state 4 → second SCC/SCDM record.
- **Service registry:** `0xD8C90` insert, `0x50F6C` key-4 AOAP registration,
  `0xD8BE4`/`0xD8D90` lookup, and `0x14007C` passing the lookup.
- **Engine start:** the real `0xDAC18` body registers services 1–10, configures
  3–6, and consumes the SCC extension rows.
- **Status delivery:** ready/lost producers, the real `0xCAC82` receiver
  dispatch, and the `0xCAA4C` opcode-table route reach the current window
  queue.
- **Presentation:** `SCC_show_ui` gates, the resource queue, and deferred state
  are mapped; the concrete window owner is runtime-supplied.

## What is not local

| Missing input | Supplied by |
|---|---|
| Engine connect callbacks `+0x250`/`+0x258` | Runtime; no writer in the image |
| `0x401CCC` window/opcode table and current object | Runtime |
| Command-3 payload | Phone / AA protocol |
| CDC property `0x7331` value | Runtime settings |
| Host event that calls `0x78A90` | Host/RTOS dispatch |
| Controller error status, phone negotiation, media/touch | Device and hardware |

These are recorded as inputs, not as proven production failures. The
demonstrated full-registry bind failure is a real mechanism, but the unit's
registry occupancy is unknown.

## Repository layout

```
.
├── README.md                 this file
├── AGENTS.md                 handoff for the next agent or contributor
├── CONTRIBUTING.md           evidence and fixture rules
├── docs/                     findings, gate details, history, hardware notes
├── scripts/                  twelve stock-image fixtures and analysis tools
├── tools/                    annotated disassembly helpers
├── firmwares/                local Sony firmware, not committed
└── research/                 derived images/data, not committed
```

Start with [docs/README.md](docs/README.md) for the documentation index.

## Reproduce

Requirements: Python 3.11+, `unicorn`, and `capstone`.

```sh
python3 -m pip install -r requirements.txt
```

Place the stock v1.27 update in `firmwares/XAV-AX1000_v127/` and extract
`main_16.bin` as described in [research/README.md](research/README.md). Then:

```sh
sha256sum research/decoded/LSO1272/main_16.bin
# c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0

./scripts/run_fixtures.sh
```

The script checks the hash before running anything. Individual fixtures can be
run from the repository root; see [scripts/README.md](scripts/README.md).

## Documentation

- [Status and gate board](docs/status.md)
- [Stock evidence](docs/stock-trace.md)
- [Gate 1: USB port and attach](docs/gate1-usb.md)
- [Gate 2: negotiation, registry, engine](docs/gate2-state.md)
- [Gate 3: source visibility and selection](docs/gate3-visibility.md)
- [Gate 4: presentation and teardown](docs/gate4-presentation.md)
- [Gate 5: decision review](docs/gate5-decision.md)
- [Hardware capture guide](docs/hardware/usb-capture.md)
- [Historical stages](docs/history/README.md)

## Firmware and legal

Sony firmware and extracted images are **not** included. They remain Sony's
property; obtain them from Sony's update service and keep them local. This
repository contains analysis, scripts, and documentation only. No modified
firmware has been flashed. No device interaction or USB traffic was part of the
offline work.

There is no license file because no distribution rights are implied for the
firmware or derived images. Treat the code and text as a research record until a
license is chosen by the repository owner.
