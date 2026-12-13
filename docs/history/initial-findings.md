# Sony XAV-AX1000: initial offline research

**Update:** [Stage 2](stage2-decryption.md) successfully decrypts and extracts all three FIR images. Statements below about unresolved format recovery describe the initial stage.

Research date: 2026-10-24 (America/Denver).

## Scope and evidence

Analyze the supplied v1.25, v1.27 and v2.00 files to investigate USB-only custom applications. No hardware interaction, flashing, modified update creation, or malformed USB traffic was performed. All nine originals remain unchanged, verified against SHA-256 hashes after analysis.

The workspace initially contained only the nine extracted firmware components. Original ZIP archives and their provenance were not supplied. Hashes identify these local samples; they do not establish authenticity against Sony downloads. The directory is not currently a Git repository. Python 3.15 is available; binwalk, strings and 7z were not found on PATH. Analysis uses Python's standard library.

## Verified binary findings

| Component | Size, every revision | v1.27 to v2.00 changed bytes | Interpretation |
|---|---:|---:|---|
| LDS*.up6 | 929,792 | 0 | Identical in all three revisions; cannot contain a newly changed patch in this sample set |
| LMC*.U88 | 780,288 | 9 | Small, precisely localized changes; semantic meaning unresolved |
| LSO*.FIR | 8,388,736 | 6,521,562 | Main target for format recovery and subsequent semantic comparison |

The v1.25-to-v1.27 comparison changes 475,421 bytes in LMC and 6,780,922 bytes in LSO. The v1.25-to-v2.00 comparison changes 475,421 bytes in LMC and 6,782,663 bytes in LSO. These are same-offset byte differences, not counts of modified instructions or functions. Relocation, compression or encoding can amplify differences.

### FIR structure

- File length is exactly 8 MiB plus 128 bytes; a 128-byte wrapper is a working hypothesis, not a decoded specification.
- Bytes at offset 0 begin `12 50`, `12 72`, and `20 00`, respectively. Their relationship to version labels is evident, but encoding remains unverified.
- Offset 0x10 contains `KRSELECO` in all revisions. Do not infer a vendor or CPU from this alone.
- Offset 0x20 contains build-like timestamps: `22NOV2021(11:13)`, `21FEB2024(01:44)`, and `29APR2024(11:46)`. These are embedded strings, not verified release dates.
- Offset 0x2F contains `SKIP`. Its meaning is unknown; it is not evidence of a verification bypass.
- No ELF, SquashFS, uImage, ZIP, xz, UBI, UBIFS or GEMINI magic was found by the limited signature scan.
- Two gzip candidates, in v1.25 and v1.27, fail decompression with invalid header flags. They are false positives.
- Whole-file entropy is approximately 7.73-7.75 bits/byte. In v2.00 one aligned 16-byte value (`b7721003008c827eaad1835823ef825c`) occurs 98,588 times when scanning from offset 128. Thus high overall entropy does not mean uniformly random data.

Repeated blocks support investigating deterministic encoding, block encryption or transformed padding. They do not establish AES, ECB, a key, or a usable decryption method. No accessible executable or filesystem has been recovered yet.

### U88 exact v1.27-to-v2.00 differences

| File offset | v1.27 byte | v2.00 byte |
|---|---|---|
| 0x14 | 6D | 68 |
| 0x15 | F7 | EA |
| 0x16 | 06 | 36 |
| 0x17 | EE | E7 |
| 0x75 | 10 | ED |
| 0xFFE | D1 | 2D |
| 0xFFF | 15 | 14 |
| 0x64FA | 9F | AD |
| 0x64FB | 0A | 7B |

These changes occupy two 4-KiB blocks. Metadata, checksums and small code edits are competing explanations. Nine changed bytes do not rule out a security fix; no role is assigned without decoding.

### UP6

All three SHA-256 digests match. Visible strings include `0605468674348442` at 0x00, `Ver01.00` at 0x40 and `68236E17` at 0x80. Their semantics are unknown. Near-8-bit entropy alone does not distinguish compression, encryption and other encodings.

## Corrections to the supplied plan and external evidence

1. [Sony's v2.00 release page](https://www.sony.com/electronics/support/mobile-cd-players-digital-media-players-xav-series/xav-ax1000/software/00274569) identifies a June 18, 2024 release and security fixes, but does not identify a CVE, affected parser or exploit. This confirms security fixes in v2.00; it does not establish that each supplied older revision fixed exploits.
2. [Sony's model-group source page](https://oss.sony.net/Products/Linux/Audio/XAV-AX5000.html) does list AX1000, but its sole package link is a [correction notice](https://prodgpl.blob.core.windows.net/download/Audio/20210513/Readme.txt). Sony says the manual's source-availability statement was erroneous and that the product contains no open-source software requiring Sony to supply corresponding source. No source archive is supplied there. This does not prove the absence of every open-source component or independently identify the OS.
3. [The AX100 research repository](https://github.com/superdavex/Sony-XAV-AX100) documents a Linux/U-Boot/GEMINI-based product. Our AX1000 samples have different packaging and no detected GEMINI header. Its architecture, keys and unsigned-update claims cannot be transferred to AX1000 without evidence.
4. [The supplied Open Android Auto analysis](https://github.com/mrmees/open-android-auto/blob/main/docs/decompiled_headunit_firmware/sony-xav.md) primarily describes AX100 and makes broader family claims. Those claims do not independently identify these AX1000 binaries.

Sources were inspected using the web tool. A direct Python download of Sony's notice failed DNS resolution; no original source download or fabricated downloaded snapshot is included.

## Architecture and update-security assessment

CPU ISA, OS, bootloader, UI framework and executable loading mechanism remain unknown. No evidence currently establishes Linux, Qt, DirectFB or an Android Auto stack in these samples. Component names alone are insufficient to assign processor roles.

No signature format, trusted public key, checksum algorithm, secure boot policy, rollback rule, or validation bypass has been established. An opaque image is not proof of authenticated updates; readable header strings are not proof of unauthenticated updates. Static ciphertext changes cannot identify the fixed vulnerability.

## USB surface and candidate execution paths

Ranked by current research value, not proven exploitability:

1. **Update file parsing and validation:** an established USB-delivered input path, and the best-supported offline investigation target. Recover FIR/U88 structure, then identify validation logic before considering modifications.
2. **USB media parsing:** a plausible runtime surface, but no vulnerable parser or execution primitive has been found. Requires recovered executable code and format-specific analysis.
3. **Existing diagnostics or application loader:** would be attractive if present; no such facility is evidenced here. Search decoded strings, dispatch tables and startup configuration once available.
4. **AX100-specific unsigned update methods:** low confidence because format compatibility is not established. Do not reuse them on AX1000.

No candidate is presently a demonstrated USB-only execution mechanism. Sony's documented USB update workflow is evidence of file ingestion, not a general debugging port or custom application loader. A Hello World build cannot yet target a verified ISA, ABI or graphics API.

## Next offline experiments

1. Obtain official ZIPs where available; hash them and compare member hashes with the supplied samples. Preserve these samples regardless of outcome.
2. Map repeated FIR blocks and region boundaries, including whether repetitions recur at 8-, 16- or larger-byte granularity. Test specific encoding hypotheses against recognizable structures and checksums; reject hypotheses that only yield isolated printable strings.
3. Decode the nine U88 differences to separate version/checksum updates from executable changes. Trace both changed blocks after identifying an encoding and ISA.
4. Recover FIR payload structure before Ghidra import. Blind disassembly can appear plausible under the wrong architecture.
5. Compare decoded v1.27 and v2.00 functions, prioritizing update validation and USB-exposed parsers. Associate a patch with a vulnerability only with supporting control-flow evidence.
6. Reproduce any credible finding using an offline parser harness or suitable emulation before proposing device interaction. Any flash or malformed USB test requires explicit approval and a demonstrated recovery plan.

Current conclusion: firmware samples are inventoried and compared; custom applications through USB remain unverified. The source-code route proposed in the attachment is unavailable at the linked Sony page, and format recovery is the immediate technical dependency.

## Reproduction and artifacts

From the project directory:

```powershell
python scripts/recon.py
python scripts/structural_checks.py
```

Both scripts read firmware only and write under `research/`. `recon.py` regenerates the baseline manifest: preserve the existing manifest before analyzing a different input set. `structural_checks.py` verifies the current inputs against that manifest.

- `SHA256SUMS.txt`: fingerprints of all nine inputs.
- `inventory.json`: lengths, header/trailer bytes, entropy, signature candidates and string counts.
- `comparisons.json`: all same-component pairwise comparisons, including changed 4-KiB blocks.
- `structural_checks.json`: repeated-block evidence, gzip validation and exact sparse U88 changes.
- `*_strings.txt`: ASCII strings of length at least eight with file offsets. Most are incidental bytes, not meaningful text; these are not comprehensive Unicode string scans.

This is a first-pass signature scan, not binwalk equivalence or exhaustive format detection. Scripts hold each image in memory and are intended for the supplied small trusted local files.
