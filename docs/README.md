# Documentation index

Start with the [status board](status.md), then the evidence record. Gate pages
hold the detailed traces; history is kept for provenance and is not current
guidance.

## Current

| Document | Purpose |
|---|---|
| [Status and gate board](status.md) | Verdict, gate table, proven chain, external inputs, next evidence |
| [Stock evidence](stock-trace.md) | USB slot/registry, both enumerations, engine/ready/lost, projection gates |
| [Gate 1 — USB port and attach](gate1-usb.md) | Host init, descriptor fetch/parse, registry, reset/IRQ, non-AA controls |
| [Gate 2 — negotiation, registry, engine](gate2-state.md) | State 1/4, AOA, keyed registry, real `0xDAC18`, command 3, ready/lost |
| [Gate 3 — source visibility](gate3-visibility.md) | App queue, window queue, labels, selection open ends |
| [Gate 4 — presentation](gate4-presentation.md) | `SCC_show_ui`, resource queue, deferred state, window owner |
| [Gate 5 — decision](gate5-decision.md) | Candidate matrix, fixture boundaries, no-patch list |
| [Hardware capture](hardware/usb-capture.md) | Phone logs, passive HS capture, equipment, capture points |

## Historical

| Document | Note |
|---|---|
| [History index](history/README.md) | Stage reports and archived gate notes |
| [Stage 5 map](stage5-android-auto.md) | Initial transport/session map; superseded in places by the stock evidence |
| [Stage 6 experiments](stage6-aa-gateway.md) | Rejected modified images; retained as a hazard record |

Stage 6 is explicitly not a base: it overwrites live `SCC_show_ui` at `0x4C7F4`.
