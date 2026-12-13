# Disassembly helpers

These are small, read-only helpers for the big-endian ARM/Thumb image. They
expect `research/decoded/LSO1272/main_16.bin` to exist.

```sh
python3 tools/aadis.py d 0x4C7F4 0x4C900 thumb
python3 tools/aadis.py d 0x31C 0x340 arm
python3 tools/aadis.py lit 0x4C7F4 0xB1EBDC
python3 tools/annotate.py 0x4C7F4 0x4C900 thumb
python3 tools/callers.py 0x4C7F4
```

- `aadis.py d` disassembles a range; `lit` finds literal words.
- `annotate.py` resolves PC-relative literal loads while disassembling.
- `callers.py` scans for direct ARM/Thumb branches to the given targets. It is a
  candidate finder; data can decode as a branch, so confirm each hit against
  the surrounding code.

Method note: ARM PC-relative literals resolve at `addr+8`; Thumb uses the
aligned PC. The annotated helper applies that rule. `tools/legacy/` contains
unmaintained one-off scripts from earlier gates; they are not part of the
fixture set.
