# Stage 2: FIR decryption and security-change evidence

Date: 2026-10-24. This report supersedes the initial report's statement that no executable payloads have been recovered. All work remains offline; no modified update, flash operation or USB traffic was produced. (Stage 3 later built an offline modified-FIR PoC; see [stage3-unsigned-update.md](stage3-unsigned-update.md).)

## Results

All three supplied FIR files decrypt with AES-128-ECB after removing their 128-byte headers. The public AX5500 key documented by [lkushinada, EDB-52143](https://www.exploit-db.com/exploits/52143) works on these AX1000 samples. This was independently validated through the image checksum, archive structures, decompression, declared file sizes and CRC32 checks of all six extracted binaries. We implemented only offline decoding and extraction, not the source's repackaging workflow.

The dominant repeated ciphertext block decodes to erased-flash padding (0xFF). Successful decryption of v2.00 does not imply acceptance of a modified v2.00 image: confidentiality and authenticity are separate properties.

## Validated container layout

Offsets below are relative to the decrypted 8-MiB payload; add 0x80 for the corresponding encrypted FIR file position.

| Offset | Contents |
|---|---|
| 0x000000 | ARM-like big-endian startup vectors and initial code/data |
| 0x0027FC | Big-endian length of recovery RAR |
| 0x002800 | RAR containing recovery_16.bin |
| 0x07FFFC | Big-endian length of main RAR |
| 0x080000 | RAR containing main_16.bin |
| 0x7FFFF0 | Big-endian checksum: sum of preceding payload bytes modulo 2^31 |
| 0x7FFFF4 | Twelve 0xFF bytes |

The additive checksum matches all three originals. This establishes a container integrity field, not the full device validation policy.

| Version | Recovery RAR bytes | Recovery binary bytes | Main RAR bytes | Main binary bytes |
|---|---:|---:|---:|---:|
| 1.25 | 255,826 | 397,560 | 6,471,327 | 11,449,208 |
| 1.27 | 255,909 | 397,680 | 6,545,967 | 11,592,320 |
| 2.00 | 255,909 | 397,680 | 6,546,997 | 11,592,640 |

The 1.27 and 2.00 recovery binaries AND their compressed archives are identical. Their recovery binary SHA-256 is `32e8f1be044d07f8444c885737b57f89186befe4b6cf2f6fd809dd6b925b0da8`. The main binary grows by only 320 bytes between these versions; the millions of changed encrypted bytes overstated the change's apparent scale because the payload includes compressed data.

## Architecture evidence

- All extracted binaries begin with big-endian words `EA000011 EA000005 EA000005 EA000005 EA000005 E1A00000`. These decode naturally as ARM branch instructions and a NOP. This strongly supports an ARM-family, big-endian startup-code interpretation. Exact CPU core, memory mapping and instruction-mode transitions need disassembly.
- Numerous TMM9200 driver names, upgrade text and SDK paths identify the TMM9200 software platform. The v2.00 main binary includes `TMM9200 UPGRADING...` at 0x1D004 and a TMM9200 SDK path beginning at 0x2AA0DC.
- Embedded paths refer to SDK version 2.75 and a 20201005 build-tree name. These are source-tree identifiers, not independently verified runtime version numbers.
- RTOS references occur in main and recovery images, but the specific OS has not been identified. No Linux or Qt conclusion is supported by this work.
- The main image contains OpenSSL and MatrixSSL strings, crypto source paths, USB task names and Android Auto-related diagnostic text. Bundled code or messages do not establish an enabled user-facing feature on AX1000.
- Sony's source-distribution correction remains what that page says; these component strings provide a separate technical observation and do not by themselves establish licensing obligations.

## Concrete v2.00 security changes

These exact strings are absent from both older main binaries and present in v2.00:

| Main binary file offset | String |
|---|---|
| 0xC2EE5 | [FIRM] SHA256 Decrypto fail |
| 0xC2F29 | [FIRM] RSA Decrypto fail |
| 0xC2F45 | [FIRM] Compare (Verifying tampering) fail !!! |

They appear together beside firmware-header/version diagnostics, making firmware authenticity verification the leading patch hypothesis. Actual signature scheme, covered data, public-key trust, failure handling, and reachability remain unverified. No vulnerability is declared from strings alone.

The literal public AES key appears in older main binaries (1.25: 0x26DDF4; 1.27: 0x286474), and in the shared recovery binary at 0x43D08. The literal is absent from the v2.00 main binary, although its FIR remains decryptable with that key. The key's absence as a literal does not prove it is unused or inaccessible.

The identical recovery image is a comparison priority, not proof of a bypass. Its entry conditions and relationship to main-firmware verification must be established before assessing it as an execution path.

[ZDI-24-878](https://www.zerodayinitiative.com/advisories/ZDI-24-878/) describes CVE-2024-23922 on AX5500. The tested shared decryption format strengthens its relevance as a comparison, but neither that advisory nor our decoding proves AX1000 exploitability.

[Sony's AX1000 recovery update page](https://www.sony.co.in/electronics/support/mobile-cd-players-digital-media-players-xav-series/xav-ax1000/software/00350734) additionally lists a fourth file, `Hash_Value.sig`. That package was not downloaded or compared in this stage. The documented recovery is for a failed CPU/MCU update state; it is not evidence that arbitrary flash damage is recoverable.

## Reproduction

Run from the project directory using PowerShell and Python 3:

```powershell
python scripts/structural_checks.py
& ./scripts/decode_fir.ps1
python scripts/extract_fir.py
python scripts/compare_decoded.py
python scripts/structural_checks.py
```

Dependencies: Windows .NET cryptography, Python standard library, tar for archive member listing, and the installed `C:\Program Files\7-Zip\7z.exe` for decompression. Windows bsdtar 3.8.9 could list the legacy RAR but failed extraction with `Prefix found: Illegal byte sequence`; 7-Zip succeeded and all CRCs were independently checked. No package installation was needed.

The scripts read originals and write only derived files under `research/`. Extraction accepts only the expected single filename for each archive and checks bounds, size and CRC. Extracted firmware is never executed. Original hashes were verified again after completion.

Artifacts:

- `decoded/LSO1250`, `decoded/LSO1272`, `decoded/LSO2000`: extracted main and recovery binaries, plus offset-bearing ASCII strings.
- `decoded/LSO*.bin`: decoded containers; accompanying RAR files are carved copies.
- `decoded_inventory.json`: all decoded hashes, validated checksums, archive lengths and CRCs.
- `decoded_evidence.json`: exact substring offsets across all six binaries.
- `main_string_delta.json`: preliminary main-image string differences. Adjacent instruction bytes sometimes become printable prefixes; do not interpret every apparent addition as a new feature.

## Next analysis targets

1. Import the main/recovery binaries into an ARM-capable disassembler, validate big-endian decoding and recover actual load addresses before assigning runtime addresses to file offsets.
2. Trace references to the new verification messages and compare the enclosing updater functions against 1.27. Establish exactly which bytes are authenticated and how failures propagate.
3. Trace shared recovery entry conditions and its validation chain. Determine whether main firmware mediates every USB update path.
4. Obtain and inspect Sony's recovery package and `Hash_Value.sig`, preserving download provenance and comparing its components against these samples.
5. Only after static control-flow evidence, design an offline validation harness. USB-only custom application execution is still unproven; no device experiment is justified by decryption alone.
