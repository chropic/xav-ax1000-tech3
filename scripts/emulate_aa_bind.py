"""Emulate the stage-6 AA bind stub with fake callees.

The stub replaces the USB-init call at 0x756E4 (Thumb):
  * init the USB stack (0x76F6E)
  * if the transport context exists, bind the AOAP callbacks (0x51364)

Cases:
  * ctx NULL -> init only, return 0
  * ctx set  -> init, then bind, return 0

Usage:
  python3 scripts/emulate_aa_bind.py [--main research/poc/main_aabind.bin]
"""
from pathlib import Path
import argparse, sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB
from unicorn import UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_LR,
                               UC_ARM_REG_SP, UC_ARM_REG_PC)

CAVE = 0x4C7F4
USB_INIT = 0x76F6E
USB_BIND = 0x51364
TRANSPORT_CTX = 0xB1EFC8
RETURN_SENTINEL = 0xBFE000


def run(image: bytes, ctx: int) -> tuple[list[int], int, int]:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0x0, 0xC00000)
    uc.mem_write(0, image)
    uc.mem_write(USB_INIT, b'\x47\x70')             # bx lr (Thumb)
    uc.mem_write(USB_BIND, (0xE12FFF1E).to_bytes(4, 'big'))  # bx lr (ARM)
    uc.mem_write(TRANSPORT_CTX, ctx.to_bytes(4, 'big'))
    uc.mem_write(RETURN_SENTINEL, (0xEAFFFFFE).to_bytes(4, 'big'))
    uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL)
    uc.reg_write(UC_ARM_REG_SP, 0xBFF000)
    uc.reg_write(UC_ARM_REG_R4, 0x1234)

    calls = []
    uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: calls.append(a)
                if a in (USB_INIT, USB_BIND) else None)
    try:
        uc.emu_start(CAVE | 1, RETURN_SENTINEL, count=100)
    except UcError as exc:
        pc = uc.reg_read(UC_ARM_REG_PC)
        raise SystemExit(f'emulation failed: {exc} at 0x{pc:x}')
    return calls, uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', default='research/poc/main_aabind.bin')
    args = ap.parse_args()
    image = Path(args.main).read_bytes()

    problems = []
    for ctx, want_calls in ((0, [USB_INIT]),
                            (0x9000, [USB_INIT, USB_BIND])):
        calls, r0, r4 = run(image, ctx)
        if calls != want_calls:
            problems.append(f'ctx {ctx:#x}: calls {[hex(c) for c in calls]}, '
                            f'expected {[hex(c) for c in want_calls]}')
        if r0 != 0:
            problems.append(f'ctx {ctx:#x}: returned {r0:#x}, expected 0')
        if r4 != 0x1234:
            problems.append(f'ctx {ctx:#x}: r4 not restored: {r4:#x}')

    if problems:
        print('FAIL:')
        for p in problems:
            print('  ' + p)
        sys.exit(1)
    print(f'OK: mock-only check of historical stub at 0x{CAVE:x} (overwrites live SCC_show_ui)')
    print('  ctx NULL: USB init only, no null deref')
    print('  ctx set : USB init -> usbdiHostBind -> return 0')


if __name__ == '__main__':
    main()
