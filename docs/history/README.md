# Historical notes

These documents are kept for provenance. They are **not** current guidance and
some conclusions were superseded by later stock traces. Use
[../status.md](../status.md) and [../stock-trace.md](../stock-trace.md) first.

| Document | What it covers |
|---|---|
| [initial-findings.md](initial-findings.md) | First pass over the three firmware sets; format recovery was still open |
| [stage2-decryption.md](stage2-decryption.md) | AES-128-ECB container, RAR layout, checksum, architecture evidence |
| [stage3-unsigned-update.md](stage3-unsigned-update.md) | v1.27 accepts a modified, re-encrypted FIR; v2.00 adds signature verification |
| [stage4-custom-app.md](stage4-custom-app.md) | Offline custom-app experiment; later found to overwrite a live ARM fall-through path |
| [gate-reports/](gate-reports/) | Earlier scratch reports; current gate pages supersede them |

The stage-3 and stage-4 artifacts are offline experiments. Nothing here was
flashed, and the stage-6 review explains why the modified images are rejected as
bases. See [../stage6-aa-gateway.md](../stage6-aa-gateway.md).

The stage-2 report documents the public AX5500 key from EDB-52143. That key is
part of the historical decode; it does not make modified images safe to flash.
