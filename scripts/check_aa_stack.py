"""Check that a main image contains the v1.27 Android Auto path.

The offsets below were recovered by static analysis
(docs/stage5-android-auto.md). This is a bounds-checked regression test: it
fails loudly if the image is not the v1.27 build we analysed, so no patch is
built against the wrong target.

Usage:
  python3 scripts/check_aa_stack.py [--main research/decoded/LSO1272/main_16.bin]
"""
from pathlib import Path
import argparse, sys

# Address -> (bytes, label). Addresses are file offsets (image is linked at 0).
WORDS = {
    0xE47DC: (b'\xe9\x2d\x40\x70', 'SCDM_start entry'),
    0xE488C: (b'\xe3\x55',       'SCDM_start: cmp tech,#3'),
    0xE4904: (b'\xeb\xff\xd8\xc3', 'SCDM_start: bl AA start'),
    0x4C6C0: (b'\xe9\x2d\x40\x70', 'SCC_start entry'),
    0x27CE:  (b'\x28\x03',       'status callback: cmp status,#3'),
    0x27EE:  (b'\xf0\x49\xef\x68', 'status callback: blx SCC_start (AA)'),
    0x2814:  (b'\xf0\x49\xef\x54', 'status callback: blx SCC_start (CarPlay)'),
    0x2BF8:  (b'\x49\x65',       'tech callback: ldr ctx literal'),
    0x2BFE:  (b'\x20\x04',       'tech callback: ctx flag = 4'),
    0x2C00:  (b'\x60\x08',       'tech callback: store flag'),
    0x2C62:  (b'\x20\x03\xbd\xf8', 'tech callback: return 3'),
    0x41D2:  (b'\x48\x92',       'tech callback registration literal'),
    0x41D4:  (b'\xf0\x4d\xe9\x1a', 'tech callback registration blx'),
    0x77A6C: (b'\x00\xb0\xfb\x18', 'USB manager slot literal'),
    0x779CC: (b'\x68\x28',       'attach rebind reads manager slot'),
    0x77C54: (b'\x68\x61',       'attach dispatch loads entry callback 1'),
    0x77C7A: (b'\x68\x61',       'attach match loads entry callback 1'),
    0x77DF8: (b'\x68\xa1',       'detach dispatch loads entry callback 2'),
    0x77E1E: (b'\x68\xa1',       'detach match loads entry callback 2'),
    0x76FDA: (b'\x68\xd1',       'periodic dispatch loads entry callback 3'),
    0x756E4: (b'\xf0\x01\xfc\x43', 'host init calls registry wipe'),
    0x756E8: (b'\xf0\x03\xfb\xfe', 'host init calls hub init'),
    0x756F4: (b'\xf0\x08\xfc\x91', 'host init calls audio/HID init'),
    0x75708: (b'\xf0\x06\xfa\xdc', 'host init calls CDC init'),
    0x75720: (b'\xf0\xa9\xfc\xe6', 'host init calls mass-storage init'),
    0x513B0: (b'\xe3\x50\x00\x00', 'bind wrapper tests registry result'),
    0x77128: (b'\x61\x22',       'config parser stores interface pointer'),
    0x78676: (b'\xf7\xfe\xfc\xfc', 'descriptor fetch calls config parser'),
    0x7880:  (b'\x49\x67\x62\xc8', 'CDC predicate setter'),
    0x4D5EC: (b'\xe5\x90\xc1\x88', 'SCC status callback load'),
    0x4A5FC: (b'\xe3\xa0\x00\x05', 'SCC status message type 5'),
    0x140D8C: (b'\xe3\xa0\x1f\x80', 'ready timer event 0x200'),
    0x140D94: (b'\xeb\xfe\x90\x17', 'ready timer calls SCDM forwarder'),
    0x1406BC: (b'\xeb\xfe\x91\xcd', 'lost path calls SCDM forwarder'),
    0xE4DF8:  (b'\xe5\x1f\x08\xf4', 'SCDM forwarder loads singleton'),
    0x4A768:  (b'\xea\xff\xfe\x12', 'status builder tail-calls enqueue'),
    0x4D608:  (b'\xe1\x2f\xff\x3c', 'SCC worker invokes status callback'),
    0x1407CC: (b'\xeb\x00\x76\xde', 'engine schedules ready timer'),
    0x140D8C: (bytes.fromhex('e3a01f80'), 'AA engine emits ready event 0x200'),
    0x140950: (bytes.fromhex('00000201'), 'AA engine lost event literal'),
    0x5140C: (b'\xe5\x1f\x16\x48', 'transport setter: load ctx'),
    0x51418: (b'\x15\x81\x00\x5c', 'transport setter: store +0x5c'),
    0x51364: (b'\xe5\x1f\x05\xa0', 'USB bind entry'),
    0x513AC: (b'\xfb\x00\x97\x0e', 'USB bind: blx usbdiHostBind'),
    0x5116C: (b'\xe9\x2d\x40\x38', 'AOAP attach handler entry'),
    0x51214: (b'\xeb\x02\x51\x20', 'AOAP attach: bl aoap attach'),
    0xE569C: (b'\xe9\x2d\x4f\xf3', 'AOAP attach entry'),
    0xE589C: (b'\xe5\x81\xa0\x00', 'AOAP attach: store handle'),
    0x50C84: (b'\xe9\x2d\x4f\xf0', 'AOAP helper entry'),
    0x50D58: (b'\xeb\xff\xed\x5b', 'AOAP helper: bl SCC_attached'),
    0xE53B0: (b'\xe9\x2d\x4f\xf0', 'AOA enable entry'),
    0xE55EC: (b'\x00\xb7\xce\x60', 'AOA enable: handle magic'),
    0xE5400: (b'\xe3\x58',       'AOA enable: cmp tech,#3'),
    0xD6500: (b'\xea\x00\x00\x03', 'tech name selector entry'),
    0xDAC18: (b'\xe9\x2d\x4f\xf0', 'AA start entry'),
}

STRINGS = {
    0x28D9: b'AndroidAuto status %s\n',
    0x28F1: b'Failed to start Android Auto!',
    0xE563C: b'Android Auto',
    0xE5680: b'Invalid tech(%d) for AOA!',
    0xD655C: b'AndroidAuto',
    0xE49D0: b'SCDM_start',
}


def sext(value: int, bits: int) -> int:
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def thumb_blx(image: bytes, addr: int) -> int:
    """Decode a Thumb BLX immediate pair and return the ARM target."""
    h1 = int.from_bytes(image[addr:addr + 2], 'big')
    h2 = int.from_bytes(image[addr + 2:addr + 4], 'big')
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xF800) != 0xE800:
        raise ValueError(f'0x{addr:x} is not a Thumb BLX')
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (j1 ^ s ^ 1) & 1, (j2 ^ s ^ 1) & 1
    off = (s << 24) | (i1 << 23) | (i2 << 22) \
        | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    return (addr + 4 + sext(off, 25)) & ~3


def arm_branch(image: bytes, addr: int) -> int:
    """Decode an ARM B/BL/BLX immediate and return the target."""
    word = int.from_bytes(image[addr:addr + 4], 'big')
    if (word & 0x0F000000) not in (0x0A000000, 0x0B000000) \
            and (word & 0xFE000000) != 0xFA000000:
        raise ValueError(f'0x{addr:x} is not an ARM branch')
    return addr + 8 + (sext(word & 0xFFFFFF, 24) << 2)


BRANCHES = {
    0x140D94: ('arm', 0xE4DF8, 'AA ready producer -> SCC status adapter'),
    0x1406BC: ('arm', 0xE4DF8, 'AA loss producer -> SCC status adapter'),
    0x14070C: ('arm', 0xE4DF8, 'AA teardown producer -> SCC status adapter'),
    0xE4E68: ('arm', 0x4A570, 'SCC status adapter -> status message builder'),
    0x27EE: ('thumb', 0x4C6C0, 'status callback -> SCC_start (AA)'),
    0x2814: ('thumb', 0x4C6C0, 'status callback -> SCC_start (CarPlay)'),
    0x2C0A: ('thumb', 0x4C2CC, 'tech callback -> SCC_attached(3)'),
    0x41D4: ('thumb', 0x5140C, 'init -> transport setter'),
    0x50D58: ('arm',   0x4C2CC, 'AOAP helper -> SCC_attached'),
    0x51214: ('arm',   0xE569C, 'attach handler -> AOAP attach'),
    0x513AC: ('arm',   0x76FEC, 'bind -> usbdiHostBind'),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', default='research/decoded/LSO1272/main_16.bin')
    args = ap.parse_args()
    image = Path(args.main).read_bytes()

    problems = []
    for addr, (want, label) in WORDS.items():
        got = image[addr:addr + len(want)]
        if got != want:
            problems.append(f'0x{addr:06X}: {label}: want {want.hex()}, '
                            f'got {got.hex()}')

    for addr, want in STRINGS.items():
        if not image.startswith(want, addr):
            problems.append(f'0x{addr:06X}: missing {want!r}')

    for addr, (kind, target, label) in BRANCHES.items():
        try:
            got = thumb_blx(image, addr) if kind == 'thumb' \
                else arm_branch(image, addr)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if got != target:
            problems.append(f'0x{addr:06X}: {label}: target 0x{got:06X}, '
                            f'expected 0x{target:06X}')

    # The tech-name selector must return a name for ids 0..5.
    for addr, want in ((0xD6548, b'None'), (0xD6550, b'iAP'),
                       (0xD6554, b'CarPlay'), (0xD6568, b'CarLife'),
                       (0xD6570, b'unknown')):
        if not image.startswith(want, addr):
            problems.append(f'0x{addr:06X}: tech name {want!r} missing')

    if problems:
        print('FAIL: image is not the analysed v1.27 Android Auto build:')
        for p in problems:
            print('  ' + p)
        sys.exit(1)

    print(f'OK: {args.main} ({len(image)} bytes) contains the v1.27 '
          f'Android Auto path')
    print('  tech ids        0=None 1=iAP 2=CarPlay 3=AndroidAuto 4=CarLife')
    print('  AA start        status 3 -> SCC_start(3) -> SCDM_start(3) -> 0xDAC18')
    print('  USB bind        0x51364 -> usbdiHostBind(0xFF/0xFF, AOAP callbacks)')
    print('  tech callback   returns 3 and calls SCC_attached(3) unconditionally')
    print('  USB accessory   handle 0xB7CE60, tech must be 3, AOA START 0x35')


if __name__ == '__main__':
    main()
