# Firmware inputs

These files are **not committed**. They are Sony firmware and stay local. The
repository only needs the stock v1.27 files, and the fixtures need only the
extracted `main_16.bin`.

## Sources

The local samples came from Sony's update service:

- v1.25 (XAV-AX1000 / XAV-V10BT):
  <https://hav.update.sony.net/ev/UsbUpdate/XAV-AX1000_XAV-V10BT/XAV-AX1000_XAV-V10BT_v125.zip>
- v1.27:
  <https://hav.update.sony.net/ev/UsbUpdate/XAV-AX1000/XAV-AX1000_v127.zip>
- v2.00:
  <https://hav.update.sony.net/ev/UsbUpdate/XAV-AX1000/XAV-AX1000_v200.zip>

Hashes identify the local samples. They do not by themselves establish
authenticity against a Sony download.

## Layout

```text
firmwares/
├── XAV-AX1000_XAV-V10BT_v125/
│   ├── LDS1250.up6
│   ├── LMC1250.U88
│   └── LSO1250.FIR
├── XAV-AX1000_v127/
│   ├── LDS1272.up6
│   ├── LMC1272.U88
│   └── LSO1272.FIR
├── XAV-AX1000_v200/
│   ├── LDS2000.up6
│   ├── LMC2000.U88
│   └── LSO2000.FIR
├── SHA256SUMS.txt
└── README.md
```

Verify from the repository root; the manifest paths are root-relative:

```sh
sha256sum -c firmwares/SHA256SUMS.txt
```

## Scope

- **v1.27 is the target.** All current evidence comes from `LSO1272` /
  `main_16.bin`.
- **v2.00 is out of scope.** It adds SHA-256 + RSA verification on the update
  path.
- **v1.25 is out of scope.** Offsets are unverified for this build.

## Decoding

`LSO*.FIR` is an AES-128-ECB container with a 128-byte header, two RAR members,
and an additive checksum. The full layout and the public key used for the
offline decode are in
[docs/history/stage2-decryption.md](../docs/history/stage2-decryption.md).

The target extraction is:

```text
LSO1272.FIR → LSO1272.bin → main_16.bin
```

with `main_16.bin` SHA-256
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.

Do not flash any modified image. The stage-3/stage-6 work is offline-only and
the historical images are not candidates.
