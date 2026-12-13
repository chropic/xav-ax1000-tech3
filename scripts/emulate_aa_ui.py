"""Emulate the AA presentation stub with fake callees.

The stub replaces `bl 0x7ED4` in the AA-ready (0x200) block:
  * replay the original 0x7ED4 call
  * call 0xD9A60(3, 0), the AA projection-UI sink
  * return to the caller

Usage:
  python3 scripts/emulate_aa_ui.py [--main research/poc/main_aafull.bin]
"""
from pathlib import Path
import argparse, sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_BIG_ENDIAN
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4,
                               UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)

CAVE = 0x4C820
INTERNAL = 0x7ED4
POST = 0xD9A60
RETURN_SENTINEL = 0xBFE000


def run(image: bytes) -> tuple[list[int], int, int, int]:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0x0, 0xC00000)
    uc.mem_write(0, image)
    uc.mem_write(INTERNAL, b'\x47\x70')                  # bx lr (Thumb)
    uc.mem_write(POST, (0xE12FFF1E).to_bytes(4, 'big'))  # bx lr (ARM)
    uc.mem_write(RETURN_SENTINEL, (0xEAFFFFFE).to_bytes(4, 'big'))
    uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL)
    uc.reg_write(UC_ARM_REG_SP, 0xBFF000)
    uc.reg_write(UC_ARM_REG_R4, 0x1234)
    uc.reg_write(UC_ARM_REG_R0, 0xE4E1C0)

    calls = []
    seen = {}

    def hook(uc, address, size, user):
        if address in (INTERNAL, POST):
            calls.append(address)
        if address == POST:
            seen['id'] = uc.reg_read(UC_ARM_REG_R0)
            seen['arg'] = uc.reg_read(UC_ARM_REG_R1)

    uc.hook_add(UC_HOOK_CODE, hook)
    try:
        uc.emu_start(CAVE | 1, RETURN_SENTINEL, count=100)
    except UcError as exc:
        pc = uc.reg_read(UC_ARM_REG_PC)
        raise SystemExit(f'emulation failed: {exc} at 0x{pc:x}')
    return calls, seen.get('id', -1), seen.get('arg', -1), \
        uc.reg_read(UC_ARM_REG_R4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', default='research/poc/main_aafull.bin')
    args = ap.parse_args()
    image = Path(args.main).read_bytes()

    calls, ui_id, ui_arg, r4 = run(image)
    problems = []
    if calls != [INTERNAL, POST]:
        problems.append(f'calls {[hex(c) for c in calls]}, expected '
                        f'{[hex(INTERNAL), hex(POST)]}')
    if ui_id != 3 or ui_arg != 0:
        problems.append(f'mock args ({ui_id:#x}, {ui_arg:#x}), expected (3, 0)')
    if r4 != 0x1234:
        problems.append(f'r4 not restored: {r4:#x}')

    if problems:
        print('FAIL:')
        for p in problems:
            print('  ' + p)
        sys.exit(1)
    print(f'OK: AA UI stub at 0x{CAVE:x}')
    print('  called mocked 0x7ED4 then mocked 0xD9A60(id=3, arg=0), r4 restored')


if __name__ == '__main__':
    main()
