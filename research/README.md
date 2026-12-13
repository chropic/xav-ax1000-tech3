# Derived research data

This directory is **not committed** except for this README. It holds extracted
images, firmware-derived strings, and analysis JSON so the public repository
stays free of Sony code.

## Required layout

```text
research/
├── decoded/
│   └── LSO1272/
│       └── main_16.bin        # stock v1.27 main image
├── poc/                       # historical modified images, optional
└── *.json, *_strings.txt      # regenerated analysis output
```

The twelve fixtures need only `research/decoded/LSO1272/main_16.bin`.

## Getting `main_16.bin`

1. Download the v1.27 update from Sony:
   <https://hav.update.sony.net/ev/UsbUpdate/XAV-AX1000/XAV-AX1000_v127.zip>
2. Verify `LSO1272.FIR`:
   `43e80c2517fbbfe5cadd92b349c8dde420b1ea0660196ea6035f9e32c38e55e1`.
3. Follow [docs/history/stage2-decryption.md](../docs/history/stage2-decryption.md)
   and the extraction helpers in `scripts/` to decrypt and unpack the main RAR.
4. Confirm the result:

```sh
sha256sum research/decoded/LSO1272/main_16.bin
# c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0
```

The container layout and checksum are documented in the stage-2 report.

## Regenerating analysis output

From the repository root, with the original files under `firmwares/`:

```sh
python3 scripts/recon.py
python3 scripts/extract_fir.py
python3 scripts/compare_decoded.py
python3 scripts/structural_checks.py
```

These write JSON and string dumps here. They are evidence aids, not fixtures.
Do not commit them, and do not treat a string match as reachability.

## Historical artifacts

`research/poc/` contains modified FIR/main images from the rejected stage-6
experiments. They are kept only for hashes and provenance; they are not bases
and must never be flashed. See
[docs/stage6-aa-gateway.md](../docs/stage6-aa-gateway.md).
