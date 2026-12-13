# AA session-start trace (stock LSO1272)

Image SHA-256 verified: `c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`. Addresses below are image offsets/runtime addresses.
`scripts/check_aa_stack.py` and `scripts/trace_stock_aa.py` also passed.

## Verified local path

`0x50C84` waits at `0x50CB8` on `ctx+0xEC` via Thumb `0x50E0` with `(r0=ctx+0xEC, r1=-1, r2=0)`, then reads the `+0x38` state of the context pointed to by `[0xB1EFC8]`.

- **State 1:** `0x50CCC` clears `+0x60`; `0x50CD0` loads the callback at `+0x5C`; `0x50CDC` calls it and `0x50CEC` stores its return in `+0x60`. Only return 3 or 4 reaches `0x50CF4`–`0x50CF8`, which calls `0xE53B0([ctx+0x34], callback_return)`. Return 0 loops at `0x50D00` and leaves `+0x60` pending; nonzero logs and clears it at `0x50D28`.
- For AA, the real Thumb callback `0x2BF8` sets the attach record’s first word to 4 and calls `SCC_attached(3, record)` at `0x2C0A`. `0x4C2CC` calls real `SCDM_handle_attach` (`0xE3CC4`) at `0x4C35C`.
- **State 4:** on a later iteration, after the `ctx+0xEC` wait, `0x50D30` requires `+0x60 != 0` and state 4. It builds a second record (`+0x44=4`, `+0x58=+0x34`, `+0x4C=&ctx+0x58`) and calls `SCC_attached(pending_tech, ctx+0x44)` at `0x50D58`. A nonzero result clears those three record fields and retries with `+0x60` intact. On success it copies `+0x60` to `+0x64`, clears `+0x60`, then calls `0x50E0` at `0x50DAC` with `r0=&ctx+0x64`. If the word is still nonzero after the wait, it calls `SCC_detached(+0x64, ctx+0x44)` at `0x50DC0`, then clears `+0x64`. Thus detach follows the state-4 check, second attach, and wait; it is **not gated by a later `+0x38` change** (there is no later read before detach).

Field use established in these paths:

| Field | Local use |
|---|---|
| `+0x34` | AOAP handle output argument to `0xE569C`; used as the first arg to `0xE53B0`, then copied to `+0x58`. |
| `+0x38` | Result written by `0x5116C` after `0xE569C`; state read by `0x50C84`. |
| `+0x44` | Second attach record’s flags word; set to 4, the bit required by tech-3 `0xE3CC4`. |
| `+0x4C` | Pointer field in that record, set to `&ctx+0x58`. |
| `+0x58` | Cached copy of the AOAP handle from `+0x34`. |
| `+0x5C` | Tech callback pointer; configured as Thumb `0x2BF9` by the provided setter path. |
| `+0x60` | Transient callback return/pending tech; retained after successful AOAP enable, then transferred to `+0x64`. |
| `+0x64` | Pending-tech/latch word passed by address to the second `0x50E0` wait, tested afterward, and cleared after detach. The wait’s underlying RTOS effect on this word is outside the local code. |

## Return contracts and byte checks

- `0x4C2CC`: null record returns `-5` (`0x4C2E0`, `mvn r0,#4`). Tech 2/3 return the `0xE3CC4` result unchanged (`0x4C360`–`0x4C424` preserve it in `r4`). Tech 1/4 return `-2`; an unrecognized tech logs and returns the handler result.
- `0xE3CC4`, tech 3: with record bit 4 and the checked `0x5100` operation successful, returns 0 (`0xE3E44`–`0xE3F2C`); missing bit 4 returns `-5` (`0xE3E48` test, `0xE3EA4`); absent SCDM singleton returns `-1` (`0xE3CDC`–`0xE3D00`). A nonzero checked `0x5100` result is returned as-is (the wrapper at `0x5100` yields 0 or -1).
- `0x4C538`: with a nonnull record it returns the lock-release result from `0x254324` (the veneer to `0x5100` at `0x4C61C`–`0x4C620`). Tech 2/3 first call `0xE3FD0` (`0x4C604`–`0x4C60C`) but discard that result; other tech values log before the same release. The null-record path returns the logger result and defines no explicit detach error code.

Spot-check bytes include `0x50CEC: e5840060` (save callback result), `0x50CF8: eb0251ac` (AOAP enable), `0x50D58: ebffed5b` (second attach), `0x50DAC: fafed0cb` (second `0x50E0` wait), `0x50DC0: ebffeddc` (detach), and `0xE3E48: e3100004` (tech-3 flag test).

## Bounded Unicorn fixture

Run: `python3 .scratch/sub2_aoap_loop.py`. It runs stock `0x50C84`, real `0x2BF8`, `0x4C2CC`, and `0xE3CC4`; it stubs the RTOS wait/release and logger boundaries, and makes `0xE53B0` return success. It stops at the next loop head after one state-1 pass.

```text
tech_callback @ 0x2bf8
SCC_attached @ 0x4c2cc args=(0x3, 0x810000)
SCDM_handle_attach @ 0xe3cc4 args=(0x3, 0x810000)
AOAP enable(handle=0xb7ce60, tech=3) -> 0
state: attach_record.flag=0x4 SCDM.active_tech=0x3
       SCDM.attach_record=0x810000 ctx+0x34=0xb7ce60
       ctx+0x38=0x1 ctx+0x60=0x3 ctx+0x64=0x0 AA_ready_flag=0x0
```

This proves those local decisions under the stated stubs only. It does not run state 4 or establish phone readiness.

## Ready/lost event producer boundary

`0x274A` is a consumer: its event argument is in `r1`/saved `r4`; the tech is `[r2+0x18]`. It constructs `0x200` at `0x2B8A`–`0x2B8E`, sets `[0xB190AC+0x14]`, and sends app message `0x82`. It compares against literal `0x201` at `0x2BAE`–`0x2BB0`, clears that flag, and sends `0x203` at `0x2BC6`. These instructions do not produce the incoming events.

The inspected `0xDAC18` AA-start body sets up protocol services through `0xDBF50`/`0x13BA54`; `0xD9A60` is the projection-resource path. Neither inspected body contains an explicit source for these event values or directly calls `0x274A`. In service setup, `0x13BA54` stores the supplied `0xDC554` callback in a per-service `+0x1C` slot, which `0x13BB10` later invokes indirectly with `BLX r3`; the inspected path does not connect that callback to `0x274A`. A direct-call scan found no `BL` to `0x274A`. The producer of the callback’s `0x200`/`0x201` argument therefore remains unproven at that indirect protocol/SCC callback handoff and its remote/session inputs.

**Not checked:** a phone/protocol trace, the state-4 RTOS wait behavior, and hardware behavior. The fixture’s successful AOAP result is synthetic; it is not evidence of phone readiness, a full AA session, or working projection.
