"""Stock app-queue dispatch for AA ready/lost records on v1.27.

Runs the real sender 0x2D9E8 and three receiver paths on one core:
ready/lost (0xCAC82 -> 0xCABA8 -> 0xCB17A) and a byte+4=0 record
(0xCAC82 -> 0xCAA4C -> opcode table -> 0xCA8F0). The app queue, its count, the current-object
graph and the window queue are synthetic; the record bytes, the byte+4
dispatch, the filter send and the forwarding are stock. This proves the route
from the AA ready/lost producers to the current window queue, not the window handler
or a visible source row.

Usage:
  python3 scripts/trace_aa_queue.py
"""
from pathlib import Path
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB
from unicorn import UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_SP)

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / 'research/decoded/LSO1272/main_16.bin'
RETURN, STACK = 0xFFF000, 0xF80000
CTX, HEAD, NODE, OBJ, SUB = 0xC10000, 0xC20000, 0xC25000, 0xC30000, 0xC40000
FWD_BASE = 0xC70000
RECORD = 0xC60000
TABLE = 0x401CCC


def write_words(uc, address: int, *values: int) -> None:
    uc.mem_write(address, b''.join(v.to_bytes(4, 'big') for v in values))


def run(uc, entry: int, *args: int, count: int = 100000) -> None:
    for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                           UC_ARM_REG_R3), args):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    uc.emu_start(entry, RETURN, count=count)


def main() -> None:
    image = IMAGE.read_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0, 0x1000000)
    uc.mem_write(0, image + bytes(0x1000000 - len(image)))
    uc.mem_write(RETURN, (0xEAFFFFFE).to_bytes(4, 'big'))

    # Synthetic UI object graph. 0xCAC82 uses [HEAD+8] as the current
    # object; 0xCABA8 uses [[HEAD]+8] and [OBJ]+0x18C for its filter queue;
    # 0xCB17A forwards to [[OBJ+8]]+0x18C.
    write_words(uc, 0xB7A810, CTX)
    write_words(uc, CTX, HEAD)
    write_words(uc, HEAD, NODE)
    write_words(uc, HEAD + 8, OBJ)
    write_words(uc, NODE + 8, OBJ)
    write_words(uc, OBJ, SUB)
    write_words(uc, SUB + 4, 2)
    write_words(uc, SUB + 0x18C, 1)
    write_words(uc, OBJ + 8, FWD_BASE)
    write_words(uc, FWD_BASE, FWD_BASE)
    write_words(uc, FWD_BASE + 0x18C, 1)
    write_words(uc, 0xB7A940, 1)

    sends, created = [], []

    def hook(core, address, _size, _user):
        if address == 0x2CB76:
            queue = core.reg_read(UC_ARM_REG_R0)
            data = bytes(core.mem_read(core.reg_read(UC_ARM_REG_R1), 16))
            sends.append((queue, data))
            core.reg_write(UC_ARM_REG_R0, 1)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))
            if queue == FWD_BASE + 0x18C:
                core.emu_stop()
        elif address == 0x2CBBC:
            core.mem_write(core.reg_read(UC_ARM_REG_R1),
                           bytes(core.mem_read(RECORD, 16)))
            core.reg_write(UC_ARM_REG_R0, 1)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))
        elif address == 0xCA8F0:
            args = (core.reg_read(UC_ARM_REG_R0),
                    core.reg_read(UC_ARM_REG_R1))
            if args[0] == 0x40:
                core.reg_write(UC_ARM_REG_R0, 1)
                core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))
            else:
                created.append(args)
                core.emu_stop()
        elif address in (0xCA8A2, 0xCA81E):
            core.reg_write(UC_ARM_REG_R0, 0)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))
        elif address == 0x2CB6E:
            core.reg_write(UC_ARM_REG_R0, 0)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)

    # Real sender: builds the record on its stack and queues it on 0xB7A894.
    run(uc, 0x2D9E8 | 1, 0x82, 1, 1, 0xF)
    assert len(sends) == 1 and sends[0][0] == 0xB7A894, sends
    record = sends[0][1]
    assert record[:4] == b'\0\0\0\x82', record.hex()
    assert record[4] == 1, record.hex()
    assert record[8:12] == bytes(4), record.hex()
    assert record[12:16] == b'\0\0\0\x0f', record.hex()

    # Real receiver: byte+4 is one, so 0xCABA8 filters and 0xCB17A forwards.
    uc.mem_write(RECORD, record)
    run(uc, 0xCAC82 | 1, count=100000)
    assert [q for q, _ in sends[1:]] == [SUB + 0x18C, FWD_BASE + 0x18C], sends
    assert all(data == record for _, data in sends[1:]), sends
    print('ready record: 0x2D9E8 -> 0xB7A894')
    print(f'  bytes={record.hex()}')
    print('receiver: 0xCAC82 -> 0xCABA8 -> 0xCB17A -> current/forward queues')
    print(f'  filter queue={sends[1][0]:#x}, forwarded={sends[2][0]:#x}, identical payload')

    # The lost record uses the same dispatch (byte+4 is also one).
    sends.clear()
    run(uc, 0x2D9E8 | 1, 0x203, 1, 0, 0)
    assert len(sends) == 1 and sends[0][0] == 0xB7A894, sends
    lost = sends[0][1]
    assert lost[:4] == b'\0\0\x02\x03', lost.hex()
    assert lost[4] == 1, lost.hex()
    sends.clear()
    uc.mem_write(RECORD, lost)
    run(uc, 0xCAC82 | 1, count=100000)
    assert [q for q, _ in sends] == [SUB + 0x18C, FWD_BASE + 0x18C], sends
    assert all(data == lost for _, data in sends), sends
    print('lost record: 0x2D9E8 -> same dispatch, identical payload')

    # Other UI records carry byte+4 zero and take 0xCAA4C's opcode-table route.
    # The table entry is synthetic; the lookup and object-create call are stock.
    uc.mem_write(TABLE, bytes(0x14))
    write_words(uc, TABLE, 0x82)        # selector 1 matches entry+0
    write_words(uc, TABLE + 4, 0x82)
    write_words(uc, TABLE + 8, 0xFFFF)
    uc.mem_write(TABLE + 0x10, b'\x01')
    sends.clear()
    run(uc, 0x2D9E8 | 1, 0x82, 0, 1, 0xF)
    assert len(sends) == 1 and sends[0][0] == 0xB7A894, sends
    table_record = sends[0][1]
    assert table_record[4] == 0, table_record.hex()
    sends.clear()
    uc.mem_write(RECORD, table_record)
    run(uc, 0xCAC82 | 1, count=100000)
    assert created == [(0x82, 0x0F)], created
    print('byte+4=0 record: 0xCAC82 -> 0xCAA4C -> opcode table ->')
    print(f'  object create=({created[0][0]:#x}, {created[0][1]:#x})')
    print('PASS: ready/lost dispatch and the byte+4=0 opcode-table route')


if __name__ == '__main__':
    main()
