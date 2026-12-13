"""Build an offline 1.27 FIR with a modified main image and valid 1.27 checks.

This reproduces the update-acceptance gap described in
docs/history/stage3-unsigned-update.md. It never talks to hardware.

Requires: openssl on PATH, and RAR 6.x (`rar` and `unrar`) because the main
image fits in the 8 MiB payload only when compressed. RAR must be able to
write the legacy RAR4 format used by the original archive (`rar -ma4`).

The v2.00 verifier hashes the file and RSA-verifies a signature, so the output
is intentionally valid for v1.27 only.

Modes:
  marker      change one marker string (stage 3 content-change proof)
  custom-app  reproduce the historical boot-hook experiment at live code 0x320
  aa-bind     reproduce the historical USB init wrapper over live SCC_show_ui
  aa-full     reproduce aa-bind plus the historical AA-ready wrapper

Target: v1.27 only (FIR header version 0x1272). v1.25 is rejected because its
offsets are unverified; v2.00 is rejected because it adds SHA-256 + RSA
verification, so no unsigned artifact is accepted there.
"""
from pathlib import Path
import argparse, hashlib, os, shutil, subprocess, sys, tempfile

HEADER = 128
IMAGE = 0x800000
RAR_OFF = 0x80000
RAR_SIZE_OFF = 0x7FFFC
CHECKSUM_OFF = 0x7FFFF0
KEY = b'TAMUL1234' + b'\0' * 7
VERSION = 0x1272        # first two header bytes, big-endian
MEMBER = 'main_16.bin'
OLD_MARKER = b'TMM9200 UPGRADING'
NEW_MARKER = b'TMM9200 CUSTOMAPP'

# 1.27 boot/main offsets. The image is linked at 0 (the reset SP literal is
# 0xB0E280, exactly the image size), so file offsets are runtime addresses.
CAVE = 0x320        # Historical experiment; live ARM fall-through from 0x31C
MAIN_HOOK = 0x4472  # `bl 0xC9470` in main(), after the pre-main init calls
STUB_MSG = b'AX1000 CUSTOM APP\n\0'
NOP = b'\xe1\xa0\x00\x00' * 16

# Historical stage 6 wrapper: init the registry, then bind if the ctx exists.
USB_INIT_CALL = 0x756E4         # `bl 0x76F6E`
USB_INIT = 0x76F6E              # memset registry + set 0x40152C sentinel
USB_BIND = 0x51364              # usbdiHostBind(0xFF, 0xFF, AOAP callbacks)
TRANSPORT_CTX = 0x00B1EFC8      # pointer created by 0x50E38
# Historical locations in live SCC_show_ui; stock BLX callers rely on the ARM entry.
AA_BIND_CAVE = 0x4C7F4
AA_UI_CAVE = 0x4C820
AA_UI_EVENT_CALL = 0x2BA0     # `bl 0x7ED4` in the 0x200 event block
AA_UI_INTERNAL = 0x7ED4
AA_UI_POST = 0xD9A60


def arm_bl(addr: int, target: int) -> bytes:
    """Encode an unconditional ARM BL. Validated against the original call."""
    off = target - (addr + 8)
    assert off % 4 == 0 and -(1 << 25) <= off < (1 << 25)
    return (0xEB000000 | ((off >> 2) & 0xFFFFFF)).to_bytes(4, 'big')


def thumb_blx(addr: int, target: int) -> bytes:
    """Encode a Thumb BLX to an ARM target. Validated against 0x27EE."""
    off = target - ((addr + 4) & ~3)
    assert off % 4 == 0 and -(1 << 25) <= off < (1 << 25)
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = (i1 ^ s ^ 1) & 1, (i2 ^ s ^ 1) & 1
    hw1 = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF)
    hw2 = 0xE800 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return hw1.to_bytes(2, 'big') + hw2.to_bytes(2, 'big')


def aa_bind_stub() -> bytes:
    """Thumb stub: init the USB stack, then bind if the transport ctx exists."""
    code = bytearray()
    emit = lambda hw: code.extend(hw.to_bytes(2, 'big'))
    here = lambda: AA_BIND_CAVE + len(code)
    emit(0xB510)                            # push {r4, lr}
    code.extend(thumb_bl(here(), USB_INIT))
    emit(0x4804)                            # ldr r0, [pc, #0x10]
    emit(0x6800)                            # ldr r0, [r0]
    emit(0x2800)                            # cmp r0, #0
    emit(0xD001)                            # beq out
    code.extend(thumb_blx(here(), USB_BIND))
    emit(0x2000)                            # movs r0, #0
    emit(0xBD10)                            # pop {r4, pc}
    emit(0x0000)                            # align
    code.extend(TRANSPORT_CTX.to_bytes(4, 'big'))
    return bytes(code)


def thumb_bl(addr: int, target: int) -> bytes:
    """Encode an unconditional Thumb BL. Validated against existing calls."""
    off = target - (addr + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24)
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = (i1 ^ s ^ 1) & 1, (i2 ^ s ^ 1) & 1
    hw1 = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF)
    hw2 = 0xD000 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return hw1.to_bytes(2, 'big') + hw2.to_bytes(2, 'big')


def custom_stub() -> bytes:
    """Thumb stub: run the original init, print a message, return to main."""
    code = bytearray()
    emit = lambda hw: code.extend(hw.to_bytes(2, 'big'))
    here = lambda: CAVE + len(code)
    emit(0xB510)                                   # push {r4, lr}
    code.extend(thumb_bl(here(), 0xC9470))         # original main init
    emit(0xB403)                                   # push {r0, r1}
    ldr_at = here()
    emit(0x4800)                                   # ldr r0, [pc, #imm]
    code.extend(thumb_bl(here(), 0x7F86))          # firmware log/printf
    emit(0xBC03)                                   # pop {r0, r1}
    emit(0xBD10)                                   # pop {r4, pc}
    while (CAVE + len(code)) % 4:
        code.append(0)
    literal_at = CAVE + len(code)
    msg_at = literal_at + 4
    code.extend(msg_at.to_bytes(4, 'big'))
    imm = (literal_at - ((ldr_at + 4) & ~3)) // 4
    code[ldr_at - CAVE:ldr_at - CAVE + 2] = (0x4800 | imm).to_bytes(2, 'big')
    assert 0 <= imm <= 0xFF and msg_at + len(STUB_MSG) <= 0x35C
    code.extend(STUB_MSG)
    return bytes(code)


def aes(data: bytes, decrypt: bool) -> bytes:
    cmd = ['openssl', 'enc', '-d' if decrypt else '-e', '-aes-128-ecb',
           '-K', KEY.hex(), '-nopad']
    return subprocess.run(cmd, input=data, capture_output=True, check=True).stdout


def tool(name: str, env: str) -> str:
    path = os.environ.get(env) or shutil.which(name)
    if not path:
        sys.exit(f'{name} not found; set {env} or put it on PATH')
    return path


def extract_main(payload: bytes, unrar: str, dest: Path) -> bytes:
    """Rebuild the main RAR from the decrypted payload and extract its member."""
    size = int.from_bytes(payload[RAR_SIZE_OFF:RAR_SIZE_OFF + 4], 'big')
    if not 0 < size <= CHECKSUM_OFF - RAR_OFF:
        sys.exit(f'bad main RAR size 0x{size:x} at 0x{RAR_SIZE_OFF:x}')
    archive = dest / 'main.rar'
    archive.write_bytes(payload[RAR_OFF:RAR_OFF + size])
    subprocess.run([unrar, 'e', '-y', '-o+', '-idq', str(archive),
                    MEMBER, str(dest) + '/'], check=True, capture_output=True)
    return (dest / MEMBER).read_bytes()


def aa_ui_stub() -> bytes:
    """Thumb stub: replay 0x7ED4, then post AA projection UI id 3."""
    code = bytearray()
    emit = lambda hw: code.extend(hw.to_bytes(2, 'big'))
    here = lambda: AA_UI_CAVE + len(code)
    emit(0xB510)                            # push {r4, lr}
    code.extend(thumb_bl(here(), AA_UI_INTERNAL))
    emit(0x2003)                            # movs r0, #3
    emit(0x2100)                            # movs r1, #0
    code.extend(thumb_blx(here(), AA_UI_POST))
    emit(0xBD10)                            # pop {r4, pc}
    return bytes(code)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--fir', default='firmwares/XAV-AX1000_v127/LSO1272.FIR')
    ap.add_argument('--out')
    ap.add_argument('--mode',
                    choices=('marker', 'custom-app', 'aa-bind', 'aa-full'),
                    default='marker')
    ap.add_argument('--rar', default='rar')
    ap.add_argument('--unrar', default='unrar')
    args = ap.parse_args()
    if args.out is None:
        args.out = {'custom-app': 'research/poc/LSO1272_customapp.FIR',
                    'aa-bind': 'research/poc/LSO1272_aabind.FIR',
                    'aa-full': 'research/poc/LSO1272_aafull.FIR'}.get(
                        args.mode, 'research/poc/LSO1272_tampered.FIR')
    rar, unrar = tool(args.rar, 'RAR'), tool(args.unrar, 'UNRAR')

    fir = Path(args.fir).read_bytes()
    assert fir[0x10:0x18] == b'KRSELECO', 'unexpected FIR header magic'
    version = int.from_bytes(fir[0:2], 'big')
    if version != VERSION:
        sys.exit(f'refusing FIR version 0x{version:04X}: this build targets '
                 f'v1.27 (0x{VERSION:04X}) only. v1.25 offsets are unverified; '
                 f'v2.00 verifies SHA-256 + RSA, so its outputs would be rejected.')
    assert len(fir) == HEADER + IMAGE, 'unexpected FIR length'
    payload = bytearray(aes(fir[HEADER:], True))
    assert len(payload) == IMAGE
    old_size = int.from_bytes(payload[RAR_SIZE_OFF:RAR_SIZE_OFF + 4], 'big')
    assert 0 < old_size <= CHECKSUM_OFF - RAR_OFF
    stub = b''

    with tempfile.TemporaryDirectory(prefix='fir-poc-') as tmp:
        tmp = Path(tmp)
        archive = tmp / 'main.rar'
        data = bytearray(extract_main(bytes(payload), unrar, tmp))
        main = tmp / MEMBER
        assert len(data) > MAIN_HOOK + 4
        if args.mode == 'marker':
            at = data.find(OLD_MARKER)
            assert at >= 0, 'marker not found'
            assert len(OLD_MARKER) == len(NEW_MARKER)
            data[at:at + len(OLD_MARKER)] = NEW_MARKER
        elif args.mode == 'custom-app':
            assert data[CAVE:CAVE + len(NOP)] == NOP, 'cave is not NOP padding'
            assert data[MAIN_HOOK:MAIN_HOOK + 4] == \
                thumb_bl(MAIN_HOOK, 0xC9470), 'unexpected call at hook'
            stub = custom_stub()
            assert len(stub) <= len(NOP), 'stub does not fit the cave'
            data[CAVE:CAVE + len(stub)] = stub
            data[MAIN_HOOK:MAIN_HOOK + 4] = thumb_bl(MAIN_HOOK, CAVE)
        else:
            # aa-bind / aa-full: bind after USB init, and optionally post the
            # AA projection UI on the 0x200 event.
            assert data[AA_BIND_CAVE:AA_BIND_CAVE + 4] == \
                b'\xe9\x2d\x40\x70', 'cave is not the SCC_show_ui prologue'
            assert data[USB_INIT_CALL:USB_INIT_CALL + 4] == \
                thumb_bl(USB_INIT_CALL, USB_INIT), \
                'unexpected call at USB init'
            stub = aa_bind_stub()
            assert len(stub) <= 32, 'bind stub exceeds historical overwrite'
            data[AA_BIND_CAVE:AA_BIND_CAVE + len(stub)] = stub
            data[USB_INIT_CALL:USB_INIT_CALL + 4] = thumb_bl(USB_INIT_CALL, AA_BIND_CAVE)
            if args.mode == 'aa-full':
                assert data[AA_UI_EVENT_CALL:AA_UI_EVENT_CALL + 4] == \
                    thumb_bl(AA_UI_EVENT_CALL, AA_UI_INTERNAL), \
                    'unexpected call in the AA-ready block'
                ui = aa_ui_stub()
                assert len(ui) <= 32, 'UI stub exceeds historical overwrite'
                data[AA_UI_CAVE:AA_UI_CAVE + len(ui)] = ui
                data[AA_UI_EVENT_CALL:AA_UI_EVENT_CALL + 4] = \
                    thumb_bl(AA_UI_EVENT_CALL, AA_UI_CAVE)
        main.write_bytes(data)
        os.utime(main, (0, 0))  # keep rebuilds close to deterministic
        # -md1m -tsm- reproduces the original 1 MiB window and flag 0x8080.
        subprocess.run([rar, 'a', '-ma4', '-m3', '-md1m', '-tsm-', '-ep',
                        '-idq', str(archive), MEMBER],
                       cwd=tmp, check=True, capture_output=True)
        new_rar = archive.read_bytes()

    # Preserve the non-0xFF trailer that starts after the old archive.
    trailer = CHECKSUM_OFF
    for i in range(RAR_OFF + old_size, CHECKSUM_OFF):
        if payload[i] != 0xFF:
            trailer = i
            break
    assert RAR_OFF + len(new_rar) <= trailer, 'new archive overlaps trailer'

    payload[RAR_SIZE_OFF:RAR_SIZE_OFF + 4] = len(new_rar).to_bytes(4, 'big')
    payload[RAR_OFF:trailer] = new_rar + b'\xFF' * (trailer - RAR_OFF - len(new_rar))
    payload[CHECKSUM_OFF:CHECKSUM_OFF + 4] = (
        sum(payload[:CHECKSUM_OFF]) % (2 ** 31)).to_bytes(4, 'big')

    out = fir[:HEADER] + aes(bytes(payload), False)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(out)

    # Self-check: decrypt, validate every 1.27 acceptance field, re-extract.
    check = bytearray(aes(out[HEADER:], True))
    assert check == payload
    assert out[:HEADER] == fir[:HEADER]
    assert out[0x10:0x18] == b'KRSELECO'
    assert int.from_bytes(out[0:2], 'big') == VERSION
    assert int.from_bytes(check[CHECKSUM_OFF:CHECKSUM_OFF + 4], 'big') == \
        sum(check[:CHECKSUM_OFF]) % (2 ** 31)
    size = int.from_bytes(check[RAR_SIZE_OFF:RAR_SIZE_OFF + 4], 'big')
    assert size == len(new_rar)
    with tempfile.TemporaryDirectory(prefix='fir-check-') as tmp:
        extracted = extract_main(check, unrar, Path(tmp))
    assert extracted == bytes(data)
    if args.mode == 'marker':
        assert data.count(NEW_MARKER) == 1
    elif args.mode == 'custom-app':
        assert data[CAVE:CAVE + len(stub)] == stub
        assert data[MAIN_HOOK:MAIN_HOOK + 4] == thumb_bl(MAIN_HOOK, CAVE)
    else:
        assert data[AA_BIND_CAVE:AA_BIND_CAVE + len(stub)] == stub
        assert data[USB_INIT_CALL:USB_INIT_CALL + 4] == \
            thumb_bl(USB_INIT_CALL, AA_BIND_CAVE)
        if args.mode == 'aa-full':
            ui = aa_ui_stub()
            assert data[AA_UI_CAVE:AA_UI_CAVE + len(ui)] == ui
            assert data[AA_UI_EVENT_CALL:AA_UI_EVENT_CALL + 4] == \
                thumb_bl(AA_UI_EVENT_CALL, AA_UI_CAVE)

    print(f'wrote {out_path} ({len(out)} bytes)')
    print(f'sha256 {hashlib.sha256(out).hexdigest()}')
    if args.mode == 'marker':
        print(f'patched main_16.bin at 0x{at:x}: {NEW_MARKER.decode()}')
    elif args.mode == 'custom-app':
        print(f'custom stub at 0x{CAVE:x}: {STUB_MSG.rstrip().decode()}')
        print(f'main_16.bin call 0x{MAIN_HOOK:x} -> 0x{CAVE:x}')
    else:
        print('Historical artifact: overwrites live SCC_show_ui.', file=sys.stderr)
        print(f'AA bind stub at 0x{AA_BIND_CAVE:x}: init 0x{USB_INIT:x}, '
              f'then bind 0x{USB_BIND:x} when the ctx exists')
        print(f'USB init call 0x{USB_INIT_CALL:x} -> 0x{AA_BIND_CAVE:x}')
        if args.mode == 'aa-full':
            print(f'AA UI stub at 0x{AA_UI_CAVE:x}: calls 0x{AA_UI_POST:x} '
                  f'(id 3) after 0x{AA_UI_INTERNAL:x}')
            print(f'AA-ready call 0x{AA_UI_EVENT_CALL:x} -> 0x{AA_UI_CAVE:x}')
    print(f'main rar {old_size} -> {size} bytes; checksum '
          f'0x{int.from_bytes(check[CHECKSUM_OFF:CHECKSUM_OFF + 4], "big"):08x}')


if __name__ == '__main__':
    main()
