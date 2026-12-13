# Gate 2 — negotiation, registry, and engine start

## Result

The wired enumerations, the keyed service registry, the real engine start body,
and the local ready/lost producers are proven on stock code. The gate is capped
on two inputs that are not in the image:

- the engine connect callbacks `+0x250`/`+0x258` on `0xC97094`, which no image
  code writes;
- the command-3 payload, which is phone/AA protocol data.

There is no proof of phone behavior, and no firmware change is justified.

Baseline: `research/decoded/LSO1272/main_16.bin`, SHA-256
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.
Emulator: Unicorn 2.x, big-endian ARM/Thumb, image mapped at address 0.

## Reproduction

From the repository root:

```sh
python3 scripts/trace_aa_state.py
python3 scripts/trace_wired_attach.py
python3 scripts/trace_wired_cases.py
python3 scripts/trace_aa_registry.py
python3 scripts/trace_aa_engine.py
python3 scripts/trace_aa_session.py
python3 scripts/check_aa_stack.py
python3 scripts/trace_usb_lifecycle.py
python3 scripts/trace_stock_aa.py
```

## Cases and observations

### Negotiation and state 1

Stock `0x5116C` reaches `GET_PROTOCOL(0xC0,0x33)`. A synthetic transfer error
returns `0xFFFFFFFF` and leaves `ctx+0x38=0`. With a version-1 reply it enters
state 1; `0x50C84` runs `0x2BF8` → `SCC_attached(3, record)` →
`SCDM_handle_attach(3, record)` → AOAP `START` with `(0xB7CE60, 3)`.

### Both enumerations on one core

`trace_wired_attach.py` runs:

1. host init (`0x756A2`) with nine registry entries;
2. phone fetch `0x789D8` → `0x5116C` → `0xE569C` (state 1);
3. the state-1 helper;
4. real `0xE53B0` AOA strings and `START` (state 2);
5. detach `0x77D50` → `0x51284` → `0xE58EC` (state 3);
6. accessory fetch (`18D1:2D00`, FF/FF bulk) → state 4 with IN `0x81`/OUT
   `0x01`;
7. the state-4 second record, `SCC_attached`/`SCDM_handle_attach`, wait at
   `ctx+0x110`, and `SCC_detached`.

Inputs: host completions, RTOS waits, AOA buffer allocation, AOAP-init seeds,
and the interface index at `port+4` (real assignment in `0x78A90` is not
executed). The AOA strings are stock image data: `Android`, `Android Auto`,
`Android Auto`, `1.0`, empty. No phone is involved.

`trace_wired_cases.py` adds a normal-mode product ID (`0x4EE7`) after the
technology latch stays at state 1, detach/retry, and a failed `GET_PROTOCOL`
leaving state 0.

### Event 4 and the registry

`0xE3CC4(3, record)` stores tech 3 and the record in SCDM `+0x30/+0x5C` and
signals `+0x12C`. The SCDM task `0xE4F74` checks record bit 2, calls
`0xD9778` → `0x14007C(record, SCDM, 0xC97094)`, and on success sets SCDM `+0x38`
and sends `0x4A570(3, 4, record)`. App `0x274A` routes event 4 to
`0x4C6C0` → `SCDM_start` `0xE47DC` → `0xDAC18`.

The registry is solved:

- `0xD8C90` inserts up to 16 entries, with no dedupe;
- its only call site is `0x50F6C` in AOAP init `0x50E38`, registering key 4 with
  `0xE652C` (validate) and `0xE6378` (bind);
- `0xE6378` requires type 3/4, key 4, and `[obj+8]->[0] == 0xB7CE60`; it
  installs the AA transport vtable at the caller-supplied `r3`;
- `0xD8BE4`/`0xD8D90` look up the key; `0x14007C` passes the lookup.

`0x14007C` then stops at `AA USB No connect_fn`: engine `+0x250`/`+0x258` have
no writer in the image or in `0xDAC18`'s callee set. That is the remaining Gate
2 input, not a registry failure.

### Engine start

`trace_aa_engine.py` runs the real `0xDAC18` with an initialized SCC context
(`[0xB1EBDC+0x94]` and `+0xB0` nonzero). It returns 0, stores the caller base at
`[0xB7BE28]`, records the engine at `[0xB7BF20+0xD0]`, registers service
handlers 1–10 through `0x13BA54`, and configures services 3–6 through `0xDBF50`
with delays `0xBB80`/`0x3E80`.

SCC extension rows come from `[0xB1EBDC+0x94]`: count at `+0x28`, table at
`+0x2C`, 0xC-byte rows. Each row calls `0x1416C4(engine, id, row, index)`, which
stores a static AA API extension at `0xAFDC90` (id, row pointer, engine at
`+0x1C`) and registers it through `0x13BA54`. `[0xB1EC8C]` (`+0xB0`) gates the
extra service 5/6 configuration. A write trace during `0xDAC18` shows only
`+0x22C`, not the connect callbacks.

### Command 3 and ready/lost

A synthetic service envelope (selector 0, flags `0x0B`, command bytes `00 03` at
payload `+4`) drives `0x13F4D4` → `0x13BE48` → `0x138A84` → `0x1407AC` and
registers timer `(0x140D84, 0xC97094, 0xBB8)`. This proves the dispatcher and
timer branch for the supplied message, not who produces it on a wired session.

- Ready `0x200`: `0x140D84` sets `r1=0x200`, calls `0xE4DF8`, and sets engine
  `+0x21C`. `0xE4DF8` → `0x4A570` → SCC worker → `0x274A`, which sets
  `[0xB190AC+0x14]` and sends `0x82(1,1,0xF)`.
- Lost `0x201`: `0x14069C`/`0x1406D8` test the flag, emit `0x201`, clear it, and
  cancel the pending timer at `0xC97094+0x214`. `0x274A` clears the AA field and
  sends `0x203(1,0,0)`.
- Duplicate ready sends two `0x82`; duplicate lost sends two `0x203`; a second
  producer call cancels the stored timer without a second event. Calling
  `0x14069C` before ready, or `0x1406D8` with a ready timer pending, cancels
  without emitting ready/lost.
- `trace_aa_state.py` also exercises the state-4 helper, failed start return
  `-7` then `0`, and a seeded engine restart. The state-4 branch there is
  seeded; the wired join is `trace_wired_attach.py`.

## Boundaries

- Synthetic: USB context/descriptors, host transfer completions, RTOS
  wait/release, queue receive, timer create/cancel, AOA buffer allocation,
  message allocation/enqueue, final app send, logging/name helpers.
- Seeded: interface index, AOAP init, SCDM/status contexts, `0xDAC18` start
  body in `trace_aa_session.py`/`trace_aa_state.py`, service envelope, state 4
  in the state fixture.
- Real: stock state helpers, AOA strings/`START`, SCC/SCDM attach, registry,
  engine body, ready/lost producers, SCC worker, `0x274A` sends.

## Open

- Engine connect callbacks `+0x250`/`+0x258` supplier.
- Real command-3 producer and payload.
- Phone negotiation/readiness and sustained media/touch; hardware validation.

See [status.md](status.md) and [stock-trace.md](stock-trace.md).
