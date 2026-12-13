# Stage 4: custom application code in the v1.27 main image

**Historical experiment. Do not flash the artifact.** The isolated emulation
exercised the modified `main` path. A subsequent
[review](../stage6-aa-gateway.md) confirmed that the overwritten NOPs are part of
an ARM fall-through path that the emulation did not exercise.

Everything here is static. The image is patched offline, the patched bytes are
disassembled, and the patched region is emulated with Unicorn. No device, USB
port or update path was touched.

## Boot chain to `main`

The image is linked at address 0, so file offsets are runtime addresses.

| Address | Instruction | Role |
|---|---|---|
| `0x004C` | reset entry | first code executed |
| `0x0060` | branch | jumps into the boot block |
| `0x0198` | `blx 0x0EE8` | early init |
| `0x01AC` | `bl 0x24D488` | platform init |
| `0x01B0` | `blx 0x24BEA8` | runtime init |
| `0x01B8` | `ldr r3,[0x0CE0]` = `0x00004461` | loads `main \| 1` |
| `0x01BC` | `bx r3` | enters Thumb `main` at `0x4460` |

`main` is small:

```
4460  b510       push {r4, lr}
4462  1c04       adds r4, r0, #0
4464  f04df899   bl   0x5159A
4468  f04ef8c4   bl   0x525F4
446c  f04ef8c6   bl   0x525FC
4470  1c20       adds r0, r4, #0
4472  f0c4fffd   bl   0xC9470
4476  f04df9e0   bl   0x5183A
447a  f000fbbb   bl   0x4BF4
447e  bd10       pop  {r4, pc}
```

(`0x4472` is the original `bl 0xC9470`; the bytes above are the untouched
image.)

## Hook

`0x320`–`0x35F` contains 16 ARM NOPs. The reset-to-`main` trace does not visit
this range, but the instruction at `0x31C` falls through it to the register
restore at `0x360`. The original assumption that this was unused padding was
incorrect.

The `bl 0xC9470` at `0x4472` is retargeted to `0x320`. The stub calls the
original function first, then logs a message:

```
0320  b510       push {r4, lr}
0322  f0c9f8a5   bl   0xC9470      ; original main init, unchanged
0326  b403       push {r0, r1}
0328  4802       ldr  r0, [pc, #8] ; -> 0x338
032a  f007fe2c   bl   0x7F86       ; firmware log/printf wrapper
032e  bc03       pop  {r0, r1}
0330  bd10       pop  {r4, pc}     ; returns to 0x4476
0332  0000       align
0334  00000338   literal -> message
0338  "AX1000 CUSTOM APP\n\0"
```

`0x7F86` is the logging wrapper used throughout the image. It calls a global
callback and has a path that returns when the callback is null. The wrapper
saves `r0` and `r1` after the original call and restores them after the
logging call. `main` passes the resulting `r0` to `0x5183A`.

## Offline PoC

`scripts/build_tampered_fir.py --mode custom-app` builds the artifact from the
supplied FIR with the same container/checksum logic as stage 3:

```sh
RAR=/path/to/rar UNRAR=/path/to/unrar \
  python3 scripts/build_tampered_fir.py --mode custom-app
```

Observed result:

| Field | Value |
|---|---|
| Output | `research/poc/LSO1272_customapp.FIR` (8,388,736 bytes) |
| SHA-256 | `9d608c60dd150e80edc8f9e2cec464a8885307e6300e47e9efeacc499bdd88c6` |
| Patched bytes | 43 bytes in `0x320`–`0x349` (stub + literal + message) and `0x4472`–`0x4475` (hook) |
| Hook | `0x4472`: `bl 0xC9470` → `bl 0x320` (`f7fbff55`) |
| Main RAR | 6,545,967 → 6,357,500 bytes; `main_16.bin` CRC valid |
| Image checksum | recomputed to `0x4DB240B9` at `0x7FFFF0` |
| Header | original 128 bytes preserved (version `0x1272`, `KRSELECO`) |

The script's self-check decrypts the output, validates the header, size field
and checksum, extracts the member, and confirms the stub and hook bytes are
byte-identical to the intended patch.

## Verification

Two checks were run on the extracted `main_16.bin`:

1. **Disassembly.** Capstone (Thumb, big-endian) decodes `0x320` as the stub
   above and `0x4472` as `bl 0x320`. The literal resolves to `0x338` and the
   message bytes are correct.
2. **Emulation.** The patched page is loaded into Unicorn (little-endian core,
   big-endian image bytes swapped per halfword for the emulator). The stub
   calls a stubbed `0xC9470`, calls a stubbed `0x7F86` with `r0 = 0x338`, and
   returns to `0x4476` with the stubbed init's `r0` preserved and `r1`, `r4`,
   and `SP` restored to their tested values. Starting at
   `0x4460` reproduces the full `main` sequence: `0x5159A`, `0x525F4`,
   `0x525FC`, the hook (`init` then message), `0x5183A`, `0x4BF4`.

This checks the tested path with stubs. It does not validate the full
firmware, the overwritten ARM path, or the logger's runtime behavior.

## Limits

- Static and emulated only. The USB update path, RAR decoder, flash write and
  reboot are still not exercised; that limitation is unchanged from stage 3.
- Logger visibility was not tested. v1.25 and v2.00 are outside the current
  research scope.

## Next

For Android Auto work, follow the [stock-only handoff](../../AGENTS.md).
