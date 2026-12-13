# Scripts

Run everything from the repository root after placing the stock image at
`research/decoded/LSO1272/main_16.bin` (see [../research/README.md](../research/README.md)).

```sh
./scripts/run_fixtures.sh
```

## Required fixtures

These twelve must pass against the stock SHA-256. Each is a local stock-code
fixture; the docstring lists its synthetic boundaries.

| Script | What it proves |
|---|---|
| `check_aa_stack.py` | Selected stock bytes, strings, and branch targets for the v1.27 AA path; fails on the wrong image. |
| `trace_usb_lifecycle.py` | Manager slot, registry roles, descriptor fetch → parser → attach → bind → `0x5116C`; reset preserves the slot but not entries. |
| `trace_usb_cases.py` | Stock host init/reset/IRQ; CDC off/on (9/10 entries); repeat fetch; full-table bind failure; null/late context; short descriptors; non-AA controls. |
| `trace_aa_session.py` | Attach/`GET_PROTOCOL`, state 1, tech-3 SCC/SCDM attach, event 4 start, locally produced ready/lost delivery. |
| `trace_aa_state.py` | Failed negotiation, state 1/4 helpers, service command-3 dispatcher and timer, duplicate ready/lost, cancellation, teardown, seeded restart. |
| `trace_wired_attach.py` | Phone enumeration → AOA strings/`START` → state 2 → detach/state 3 → accessory `18D1:2Dxx` → state 4 → second record, all on one core. |
| `trace_wired_cases.py` | Normal-mode PID after the tech latch, detach/retry, failed `GET_PROTOCOL` through the wired path. |
| `trace_aa_registry.py` | `0xD8C90` insert, AOAP key-4 owner `0x50F6C`, `0xD8BE4`/`0xD8D90` lookup, and `0x14007C` reaching the documented missing-callback branch. |
| `trace_aa_engine.py` | Real `0xDAC18`: services 1–10, services 3–6 configuration, SCC extension rows. |
| `trace_aa_queue.py` | Real ready/lost sender, `0xCAC82` dispatch, `0xCABA8`/`0xCB17A` forwarding, and the `0xCAA4C` opcode table with a synthetic entry. |
| `trace_presentation_cases.py` | Stock resource sender/worker/parser/callback call site with a synthetic FIFO item. |
| `trace_stock_aa.py` | Status-callback branches, AA ready/lost state, projection API membership/gates, CarPlay control. |

## Analysis and extraction

Not part of `run_fixtures.sh`; these need the original firmware or extracted
images under `firmwares/` or `research/`.

| Script | Purpose |
|---|---|
| `extract_fir.py` | Validate and extract known single-member RARs from decoded FIR copies. |
| `compare_decoded.py` | Compare extracted applications and record offset-bearing evidence. |
| `recon.py` | Inventory, entropy, strings, magic scan, and pairwise diffs. |
| `structural_checks.py` | Structural/gzip checks and exact LMC 1.27→2.00 diff. |
| `build_tampered_fir.py` | Offline v1.27 FIR builder used for the historical stage-3 experiment. Never flash its output. |
| `emulate_aa_bind.py` | Historical bind-wrapper order/argument test. |
| `emulate_aa_ui.py` | Historical UI-wrapper order/argument test. |
| `decode_fir.ps1` | PowerShell helper for the FIR decode flow. |

## Conventions

- Addresses are file offsets; the image is linked at 0.
- The image is big-endian ARM/Thumb. ARM PC-relative literals resolve at
  `addr+8`; Thumb at the aligned PC.
- A fixture prints `PASS`/`OK`; a failure must be loud, not a silent return.
- Do not add a fixture that mocks the consumer and then claims the consumer's
  gate.
