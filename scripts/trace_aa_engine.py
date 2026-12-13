"""Real 0xDAC18 AA engine setup on stock LSO1272 v1.27.

This runs the AA start body itself, directly, with an initialized SCC context
seeded. It does not prove reachability: event 4 is gated by the externally
supplied engine connect callbacks (see docs/gate2-state.md).

Observed contract:
- arg0 is stored at [0xB7BE28] (the projection/UI base);
- arg1 must be a nonzero SCDM context; the engine is the fixed 0xC97094;
- the SCC context field at 0xB1EBDC+0x94 must be nonzero, and
  0xB1EBDC+0xB0 selects the additional service 5/6 configuration;
- 0x13BA54 registers AA service handlers and 0xDBF50 configures services
  3-6;
- if the SCC object at [0xB1EBDC+0x94] has a table at +0x2C with count at
  +0x28, 0xDAC18 iterates it (0xC-byte rows) and calls
  `0x1416C4(engine, id, row, index)`, which stores an AA API extension at
  the static table 0xAFDC90 and registers it through 0x13BA54. This is not
  the engine connect callback pair at engine+0x250/+0x258; those remain
  unset by the whole callee set.

Usage:
  python3 scripts/trace_aa_engine.py
"""
from pathlib import Path
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import trace_aa_state as T

SCDM = 0xC60000
SCC = 0xB1EBDC            # fixed SCC application context
UI = 0xCC0000             # synthetic UI/resource block
ROWS = 0xCD0000           # synthetic SCC extension row table
ENGINE = 0xC97094         # fixed AA engine context
EXT_TABLE = 0xAFDC90      # static AA API extension table


def main() -> None:
    uc = T.new_core()
    uc.mem_write(SCC, bytes(0x120))
    T.write_words(uc, SCC + 0x94, UI)        # SCC UI field: nonzero
    T.write_words(uc, SCC + 0xB0, UI + 0x100)
    uc.mem_write(UI, bytes(0x400))
    T.write_words(uc, 0xB7CE5C, SCDM)
    uc.mem_write(SCDM, bytes(0x200))

    registered, configured = [], []

    def hook(core, address, _size, _user):
        if address == 0x13BA54:
            registered.append(core.reg_read(UC_ARM_REG_R1))
        elif address == 0xDBF50:
            configured.append(tuple(core.reg_read(reg) for reg in
                                    (UC_ARM_REG_R1, UC_ARM_REG_R2,
                                     UC_ARM_REG_R3)))

    uc.hook_add(UC_HOOK_CODE, hook)
    assert T.call(uc, 0xDAC18, (1, SCDM), count=300000) == 0
    assert T.read_word(uc, 0xB7BE28) == SCDM
    assert T.read_word(uc, 0xB7BF20 + 0xD0) == ENGINE
    assert registered == list(range(1, 11)), registered
    assert configured == [(3, 3, 0xBB80), (4, 1, 0x3E80),
                          (5, 3, 0xBB80), (6, 1, 0x3E80)], configured
    print('0xDAC18: real AA engine start body')
    print(f'  [0xB7BE28]={SCDM:#x}, engine={ENGINE:#x}')
    print(f'  registered service handlers={registered}')
    print(f'  configured services={[(s, n) for s, n, _ in configured]}')
    extension_case()
    print('PASS: stock AA engine setup runs with an initialized SCC context')


def extension_case() -> None:
    """The SCC object's extension table is consumed, not copied."""
    uc = T.new_core()
    uc.mem_write(SCC, bytes(0x120))
    T.write_words(uc, SCC + 0x94, UI)
    T.write_words(uc, SCC + 0xB0, 0)
    uc.mem_write(UI, bytes(0x40))
    T.write_words(uc, UI + 0x28, 1)          # one extension row
    T.write_words(uc, UI + 0x2C, ROWS)
    uc.mem_write(ROWS, bytes.fromhex('00000077 00000000 00000000'))
    T.write_words(uc, 0xB7CE5C, SCDM)
    uc.mem_write(SCDM, bytes(0x200))
    calls = []

    def hook(core, address, _size, _user):
        if address == 0x1416C4:
            calls.append(tuple(core.reg_read(reg) for reg in
                               (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                UC_ARM_REG_R2, UC_ARM_REG_R3)))

    uc.hook_add(UC_HOOK_CODE, hook)
    assert T.call(uc, 0xDAC18, (1, SCDM), count=300000) == 0
    assert calls == [(ENGINE, 8, ROWS, 0)], calls
    assert T.read_word(uc, EXT_TABLE) == 8
    assert T.read_word(uc, EXT_TABLE + 0xC) == ROWS
    assert T.read_word(uc, EXT_TABLE + 0x1C) == ENGINE
    assert T.read_word(uc, ENGINE + 0x250) == 0
    assert T.read_word(uc, ENGINE + 0x258) == 0
    print('SCC table [0xB1EBDC+0x94]+0x28/+0x2C:')
    print(f'  row 0 -> 0x1416C4{tuple(hex(x) for x in calls[0])}')
    print(f'  extension table {EXT_TABLE:#x}: id=8, row, engine')
    print('  engine +0x250/+0x258 still unset (connect callbacks not this table)')


if __name__ == '__main__':
    main()
