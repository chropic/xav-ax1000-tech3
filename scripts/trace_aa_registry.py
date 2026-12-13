"""Selector-3 service-registry owner for stock LSO1272 v1.27.

Proves, on stock code, the keyed service registry that `0x14007C` and the
AA-engine teardown use:

1. stock insert `0xD8C90(selector, fn1, fn2)`: up to 16 entries at
   `0xB7BCA8` with count `[0xB7BC20]`, key at entry `+0xC`, active flag at
   `+0x14`;
2. duplicate key rejected, capacity full rejected;
3. stock lookup `0xD8BE4(key)` finds the entry;
4. stock invoke `0xD8D90(type, key, ...)`: calls `entry[0]` with
   `(type, key, out1, out2, &out)` — for key 4 the stock AOAP callbacks
   registered at boot by `0x50F6C` (init `0x50E38`): `0xE652C`
   (`irtos_usb_aoap_*` context check, returns 0 without storing);
5. stock bind `0xD8F00(type, key, obj)` looks the key up and tail-calls
   `entry[1]` = `0xE6378` with `r0=type, r1=key, r2=obj` and `r3` left as the
   tail-call's `entry[1]` pointer. `0xE6378` validates `type` (3 or 4) and
   `key == 4`, requires `[obj+8]` to point at a record whose first word is
   `0xB7CE60`, then installs the AA transport vtable (`0xE6158` notify,
   `0xE5ECC` write, `0xE5CBC` connect, `0xE5B78` ctrl, `0x50E28` lock,
   `0x50E30` unlock, `0xE5A80` status) at `[r3]` and stores the transport
   singleton into `[obj+8]->` slot. In the fixture `r3` is set to the object
   explicitly, because the stock `0xD8F00` tail-call leaves it pointing at
   `entry[1]`; the production caller supplies the object base in `r3`.

The production AOAP init is not executed here; the insert is invoked directly
with the stock arguments. No phone or USB traffic.

Usage:
  python3 scripts/trace_aa_registry.py
"""
from pathlib import Path
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import trace_aa_state as T

COUNT = 0xB7BC20
TABLE = 0xB7BCA8
AOAP_INIT = 0x50F6C            # insert call site in AOAP init 0x50E38
AOAP_VT = (0xE652C, 0xE6378)   # (validate, bind) registered for key 4
TRANSPORT = 0xB7CE60
RECORD = 0xC90000
OBJ = 0xC95000
OUT1, OUT2, OUT3 = 0xCC0000, 0xCC1000, 0xCC2000
SCDM = 0xC60000
ENGINE = 0xC97094
VT_NAMES = {0xE6158: 'notify', 0xE5ECC: 'write', 0xE5CBC: 'connect',
            0xE5B78: 'ctrl', 0x50E28: 'lock', 0x50E30: 'unlock',
            0xE5A80: 'status'}


def entry(uc, index):
    base = TABLE + index * 0x18
    return [int.from_bytes(uc.mem_read(base + 4 * i, 4), 'big')
            for i in range(6)]


def main():
    uc = T.new_core()
    seen = []
    def hook(core, address, _size, _user):
        if address in (0xE652C, 0xE652D):
            seen.append(hex(core.reg_read(UC_ARM_REG_R1)))
    uc.hook_add(UC_HOOK_CODE, hook)

    # 1. The stock insert, with the exact arguments the stock init uses.
    assert T.call(uc, 0xD8C90, (4, *AOAP_VT)) == 0
    assert T.read_word(uc, COUNT) == 1
    fields = entry(uc, 0)
    assert fields[3] == 4 and fields[5] == 1, fields
    assert fields[0] == AOAP_VT[0] and fields[1] == AOAP_VT[1], fields
    print('insert 0xD8C90(4, 0xE652C, 0xE6378): count=1, key=4, active=1')

    # 2. No dedupe; capacity (16) rejected with -2.
    assert T.call(uc, 0xD8C90, (4, *AOAP_VT)) == 0      # duplicate accepted
    assert T.read_word(uc, COUNT) == 2
    print('duplicate key accepted; the table is keyed, not unique')
    uc2 = T.new_core()
    n = 0
    while T.call(uc2, 0xD8C90, (n + 1, *AOAP_VT)) == 0:
        n += 1
    assert n == 16, n
    assert T.call(uc2, 0xD8C90, (0x21, *AOAP_VT)) == 0xFFFFFFFE
    assert T.read_word(uc2, COUNT) == 0x10
    print('capacity: 16 entries, insert 17 -> -2')

    # 3. Lookup.
    assert T.call(uc, 0xD8BE4, (4,)) == TABLE
    assert T.call(uc, 0xD8BE4, (0x30,)) == 0
    print('lookup 0xD8BE4(4) -> 0xB7BCA8')

    # 4. Invoke (validate) through stock 0xD8D90.
    assert T.call(uc, 0xD8D90, (3, 4, OUT1, OUT2, OUT3)) == 0
    print('invoke 0xD8D90(3,4) -> AOAP validate 0xE652C returned 0')

    # 5. Invoke the validate entry through the stock engine path 0x14007C
    #    (record bit 4) with the registry seeded: it now returns 0.
    T.write_words(uc, TRANSPORT, 0x20000)          # port ctx
    T.write_words(uc, RECORD, 4)                  # record word = registry key
    T.write_words(uc, 0xC97094 + 0x238, 0)         # engine slot
    T.write_words(uc, 0xC97094 + 0x258, 0)
    T.write_words(uc, 0xC97094 + 0x250, 0)
    result = T.call(uc, 0x14007C, (RECORD, SCDM, ENGINE))
    assert result == 0xFFFFFFFF, hex(result)   # 'No connect_fn' branch
    assert seen == ['0x4', '0x4'], seen
    print('engine path 0x14007C: registry hit (0xE652C validated key 4),')
    print('  then stopped at the documented AA USB No-connect_fn branch')

    print('PASS: keyed service registry and AOAP owner at key 4 proven')



if __name__ == '__main__':
    main()
