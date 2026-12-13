# Stage 3: v1.27 accepts a modified, re-encrypted FIR

Date: 2026-12-12. All work is offline. No hardware was touched and no USB
traffic was produced. This report supersedes the "no modified update" wording
in the earlier reports: an offline modified update now exists as a PoC.

## Result

The v1.27 update path has no cryptographic authenticity check. It accepts a
firmware image if, after the fixed AES-128-ECB decryption, the image has:

1. the expected file size,
2. `KRSELECO` at plaintext header offset 0x10,
3. the additive 31-bit checksum at image offset 0x7FFFF0.

All three fields are attacker-controlled. v2.00 adds a SHA-256 + RSA
verification function on the same path; v1.25 and v1.27 contain none of its
strings or calls. This is the same "insufficient verification of data
authenticity" class as CVE-2024-23922 / ZDI-24-878 on the AX5500, now supported
by AX1000 control-flow evidence rather than by an advisory alone.

The primitive is arbitrary modification of the main firmware image delivered
by a normal USB update. Turning that into a custom application still requires a
payload that runs on the target; the update check itself is no longer the
obstacle on v1.27.

## Control flow

File offsets equal virtual addresses (base 0). Code is Thumb big-endian; the
startup vector table is ARM big-endian.

### v1.27: acceptance without a signature

| Address | Role |
|---|---|
| `0x2365E` | USB callback. Calls the file-list check `0xC344C`, then the header check `0xC2F9C`. |
| `0xC344C` | File-list/type check; on success starts the update task `0xC3222`. |
| `0xC2F9C` | Reads the 128-byte plaintext header via `0xC2B1A`; returns 1 if it validates. No hash, no signature. |
| `0xC31E2`, `0xC3496` | Update task variants. Call the size gate `0xC2CBC`, then the update job `0xC3098`. |
| `0xC2CBC` | Opens the candidate file and accepts it when its size is at most the table entry for that firmware type plus 0x80. |
| `0xC2B1A` | Reads 0x80 bytes from the file and calls `0xC2A6C`. |
| `0xC2A6C` | Compares header+0x10 with `KRSELECO`; prints `VERSION = %02X%02X` from bytes 0–1 and `DATE = %s` from +0x20; compares +0x30 with `SKIP`. Only the magic mismatch returns 0; the `SKIP` result is logged and ignored. |
| `0xC3098` | Update job: logs `Start of Firmware Update`, re-validates the header, verifies the image checksum via `0xC2F54`, writes/flashes, logs the duration and `Firm update job done`. |
| `0xC2F54` | Sums image bytes until the `5A5A5A5A` / `A5A5A5A5` markers and compares the sum with the dword at 0x7FFFF0. Prints `check sum`, `ROM sum` and `Image checksum fail`. |

`0xC2F54` confirms the checksum is over the decrypted image, not the AES
ciphertext: the marker pair exists only in the decoded payload, at 0x7FFFE0
and 0x7FFFE4, and the stored dword equals `sum(payload[:0x7FFFF0]) mod 2^31`.

### v2.00: the inserted verification

| Address | Role |
|---|---|
| `0x23776` | USB callback equivalent. Calls file-list check `0xC3602`, then verifier wrapper `0xC311E`. |
| `0xC311E` | Wrapper around `0xC2BDE`; returns 0 and prints `[FIRM] There is no device connected.` on failure. |
| `0xC2BDE` | Reads the file, hashes it (`0xEE358`), reads the signature data, RSA-decrypts it (`0xEE36A`), then compares 32 bytes. Returns 1 only on a match. |
| `0xC338E`, `0xC33C2` | Additional call sites in the v2.00 update task. |

The failure strings for that function (`File Read fail`, `SHA256 Decrypto
fail`, `File Read_2 fail`, `RSA Decrypto fail`, `Compare (Verifying tampering)
fail !!!`) exist only in v2.00. A byte search for those strings returns 0
matches in the v1.25 and v1.27 main images.

The AES key is static and public: `TAMUL1234` followed by seven zero bytes.
It is present in the v1.25 and v1.27 main images and the shared recovery
binary. Re-encryption is therefore not an obstacle to an attacker who has the
FIR format.

## Offline PoC

`scripts/build_tampered_fir.py` reproduces the artifact from the supplied FIR:

```sh
RAR=/path/to/rar UNRAR=/path/to/unrar python3 scripts/build_tampered_fir.py
```

It requires OpenSSL and RAR 6.x. The main image only fits in the 8 MiB payload
when compressed, so the script rebuilds the single-member RAR4 archive with
`-ma4 -m3 -md1m -tsm-`, reproducing the original method `0x33` and header
flags `0x8080`.

Observed result:

| Field | Value |
|---|---|
| Output | `research/poc/LSO1272_tampered.FIR` (8,388,736 bytes) |
| SHA-256 | `062dd43724434fdaa01657bb5c558e60fdd590840c07cd2f8472eabe6a74612a` |
| Patched marker | `main_16.bin` offset `0x1CEEC`: `TMM9200 UPGRADING` → `TMM9200 CUSTOMAPP` (same length) |
| Main RAR | 6,545,967 → 6,357,491 bytes; member still `main_16.bin`, 11,592,320 bytes, valid CRC |
| Image checksum | recomputed to `0x4DB245E7` at 0x7FFFF0 |
| Header | original 128 bytes preserved, including version `0x1272`, `KRSELECO`, date and `SKIP` |

The script's self-check decrypts the output, validates the header, size field
and checksum, extracts the member, and confirms it is byte-identical to the
patched main image. The output is valid for the v1.27 acceptance path above.

The generated artifact is intentionally not valid for v2.00: producing the
required RSA value needs the private key.

## Limits

- Static analysis only. The acceptance sequence is read from the binary; it
  has not been exercised on a device, emulator or the real USB stack.
- The device's RAR decoder is assumed to accept the rebuilt RAR4 stream. The
  stream was chosen to match the original format, method, window and flags,
  and the member CRC is valid, but this is not proof against a custom decoder.
- The exact bytes covered by the v2.00 hash (whole FIR versus header) are not
  settled here. Either way, no equivalent check exists in v1.27. If the hash
  covers only the 128-byte header, v2.00 may share the flaw; that needs its own
  check and is not claimed here.
- v1.27 shows no rollback or version comparison after the header print, but a
  version rule higher in the USB handler cannot be excluded from these paths.
- No recovery or flash-damage experiment was attempted. The unchanged recovery
  image and Sony's `Hash_Value.sig` package remain separate questions.

## Next

This is historical container and validation evidence. The later
[experiment review](../stage6-aa-gateway.md) identifies a blocking issue with
the overwritten ARM instruction range. For the current v1.27 Android Auto
investigation, follow the [stock-only handoff](../../AGENTS.md).
