"""Wired accessory re-enumeration join for stock LSO1272 v1.27.

One core, stock code:

1. host init 0x756A2: nine registry entries (CDC guard 0);
2. 0x789D8 descriptor fetch -> 0x7836A/0x77072 -> 0x77AF4 -> bind ->
   0x5116C -> 0xE569C GET_PROTOCOL reply 1 -> AOAP state 1;
3. 0x50C84 state 1 -> 0x2BF8 -> SCC/SCDM attach -> real 0xE53B0:
   five accessory strings and START -> technology 3, AOAP state 2;
4. 0x77D50 detach -> 0x51284 -> 0xE58EC: state 3;
5. 0x789D8 accessory fetch (VID 0x18D1, PID 0x2D00, FF/FF bulk) ->
   0x5116C -> 0xE569C: state 4, endpoint discovery;
6. 0x50C84 state 4 -> second attach record, SCC/SCDM attach, wait,
   SCC/SCDM detach.

Synthetic boundaries: host transfer completions at 0x7AC10 and 0x7770E,
RTOS wait/signal, logging/name lookups, AOA transfer buffer allocation, and
the AOAP init seeds (transport+0x5C callback, 0x3FEEC0 record). No phone.

Usage:
  python3 scripts/trace_wired_attach.py
"""
from pathlib import Path
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_R4, UC_ARM_REG_SP)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import trace_usb_cases as C
import trace_usb_lifecycle as L

TRANSPORT = 0xC10000          # [0xB1EFC8]
PORT1 = 0xC20000              # phone enumeration port context
PORT2 = 0xC30000              # accessory enumeration port context
DEV1, CFG1 = 0xC40000, 0xC42000
DEV2, CFG2 = 0xC44000, 0xC46000
RECORD = 0xC50000             # [0x3FEEC0], first attach record
SCDM = 0xC60000               # [0xB7CE5C]
AOA_BUF = 0xC70000            # 0x7917E allocation boundary
STACK, RETURN = 0xF80000, 0xFFF000

PHONE_DEV = L.DESCRIPTOR
PHONE_CFG = L.CONFIG_DESC
ACC_DEV = bytes.fromhex('1201000200000040d118002d000001020301')
ACC_CFG = bytes.fromhex('090220000101008032'
                        '0904000002ffff0000'
                        '07058102000200'
                        '07050102000200')


def read_word(uc, address: int) -> int:
    return int.from_bytes(uc.mem_read(address, 4), 'big')


def write_words(uc, address: int, *values: int) -> None:
    uc.mem_write(address, b''.join(v.to_bytes(4, 'big') for v in values))


def call(uc, entry: int, *args: int, count: int = 400000) -> int:
    for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                           UC_ARM_REG_R3), args):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    uc.emu_start(entry, RETURN, count=count)
    return uc.reg_read(UC_ARM_REG_R0)


def main() -> None:
    image = L.load_image(ROOT / 'research/decoded/LSO1272/main_16.bin')
    uc = C.new_host(image, 0)
    assert C.init_host(uc) == 0
    C.assert_host_registry(uc, 0)

    # Boundaries shared by the fetch and session phases.
    for address in (0xD8AF0, 0xD64F4, 0xD6578, 0xE0AA4, 0xE0938, 0xE4484):
        L.arm_ret(uc, address, 0)
    L.thumb_zero(uc, 0x50E0)                  # RTOS wait
    L.thumb_zero(uc, 0x5100)                  # RTOS signal / SCC unlock
    L.thumb_zero(uc, 0x2D9E8)                 # app message send
    for address, value in ((0x7917E, AOA_BUF), (0x79198, 0)):
        uc.hook_add(UC_HOOK_CODE,
                    lambda c, a, s, u, v=value: (
                        c.reg_write(UC_ARM_REG_R0, v),
                        c.reg_write(UC_ARM_REG_PC, c.reg_read(UC_ARM_REG_LR)))
                    if a == address else None,
                    begin=address, end=address)

    # Host descriptor completion: the only USB input for the two fetches.
    descriptors = {0x0100: PHONE_DEV, 0x0200: PHONE_CFG}
    seen = L.descriptor_completion(uc, descriptors)

    # Protocol completion at 0x7770E: GET_PROTOCOL reply and AOA requests.
    controls, requested = [], []

    def usb_control(core, address, _size, _user):
        if address != 0x7770E:
            return
        sp = core.reg_read(UC_ARM_REG_SP)
        words = [int.from_bytes(core.mem_read(sp + 4 * i, 4), 'big')
                 for i in range(4)]
        request_type = core.reg_read(UC_ARM_REG_R2)
        request = core.reg_read(UC_ARM_REG_R3)
        buffer = core.reg_read(UC_ARM_REG_R1)
        length = words[2]
        data = bytes(core.mem_read(buffer, length)) if length else b''
        controls.append((request_type, request, words[0], words[1], length))
        requested.append(data)
        if (request_type, request) == (0xC0, 0x33):
            core.mem_write(buffer, b'\x01')
        if words[3]:
            done = 1 if (request_type, request) == (0xC0, 0x33) else length
            core.mem_write(words[3], done.to_bytes(4, 'big'))
        core.reg_write(UC_ARM_REG_R0, 0)
        core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, usb_control, begin=0x7770E, end=0x7770E)

    # Host enumeration input: port+4 is the interface/endpoint index that
    # 0x78A90 assigns before 0x789D8. This fixture does not run that path;
    # mark the port before the attach dispatch so 0x5116C accepts it and the
    # descriptor fetch still takes its first-enumeration path.
    uc.hook_add(UC_HOOK_CODE,
                lambda c, a, s, u: c.mem_write(
                    c.reg_read(UC_ARM_REG_R4) + 4, b'\x01'),
                begin=0x78A86, end=0x78A86)

    binds, attaches = [], []
    L.record(uc, 0x513B0, 1, binds)
    L.record(uc, 0x5116C, 1, attaches)

    # Phase 1: phone fetch and attach, state 1.
    L.prepare_bind(uc)
    write_words(uc, L.CTX_GLOBAL, TRANSPORT)  # [0xB1EFC8]
    for address in C.FETCH_GATES:
        L.thumb_zero(uc, address)
    uc.mem_write(PORT1, bytes(0x600))
    write_words(uc, PORT1 + 8, DEV1, CFG1)
    uc.mem_write(PORT1 + 5, b'\x01')
    assert L.call(uc, 0x789D8 | 1, PORT1) == 0, 'phone fetch failed'
    assert binds == [(0,)], binds
    assert attaches == [(PORT1,)], attaches
    assert L.aa_entry(uc) is not None, 'AA entry missing after phone fetch'
    assert read_word(uc, TRANSPORT + 0x34) == 0xB7CE60, 'AOAP handle not stored'
    assert read_word(uc, TRANSPORT + 0x38) == 1, 'phone attach did not reach state 1'
    assert read_word(uc, 0xB7CE60) == PORT1, 'AOAP singleton did not take the port'
    assert controls == [(0xC0, 0x33, 0, 0, 2)], controls
    print('phone attach: 0x789D8 -> 0x77AF4 -> bind=0 -> 0x5116C -> state 1')
    print(f'  requests={[(hex(t), hex(r)) for t, r, *_ in controls]}')

    # Phase 2: state-1 helper, real AOA strings and START.
    write_words(uc, TRANSPORT + 0x5C, 0x2BF9)  # AOAP init tech callback
    write_words(uc, TRANSPORT + 0x60, 0, 0)
    write_words(uc, 0x3FEEC0, RECORD)          # AOAP init attach record
    write_words(uc, RECORD, 0)
    write_words(uc, 0xB7CE5C, SCDM)            # SCDM singleton
    write_words(uc, SCDM + 0x5C, 0, 0)
    write_words(uc, SCDM + 0x30, 0)

    calls = []

    def stop_state1(core, address, _size, _user):
        if address in (0x2BF8, 0x4C2CC, 0xE3CC4, 0xE53B0):
            calls.append((address, core.reg_read(UC_ARM_REG_R0),
                          core.reg_read(UC_ARM_REG_R1)))
        elif address == 0x50CAC and any(c[0] == 0xE53B0 for c in calls):
            core.emu_stop()

    uc.reg_write(UC_ARM_REG_R1, TRANSPORT)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    handle = uc.hook_add(UC_HOOK_CODE, stop_state1)
    try:
        uc.emu_start(0x50C84, RETURN, count=400000)
    finally:
        uc.hook_del(handle)

    assert [c[0] for c in calls] == [0x2BF8, 0x4C2CC, 0xE3CC4, 0xE53B0], calls
    assert calls[1][1:] == (3, RECORD), calls[1]
    assert calls[2][1:] == (3, RECORD), calls[2]
    assert calls[3][1:] == (0xB7CE60, 3), calls[3]
    assert read_word(uc, 0xB7CE64) == 3, 'technology latch not set'
    assert read_word(uc, 0xB7CE68) == 2, 'AOA START did not advance to state 2'
    assert read_word(uc, 0xB7CE7C) == 0xD118E74E, 'vendor/product not recorded'
    expected = ([(0xC0, 0x33, 0, 0, 2)]
                + [(0x40, 0x34, 0, i, len(d)) for i, d in enumerate(requested[1:6])]
                + [(0x40, 0x35, 0, 0, 0)])
    assert controls == expected, controls
    strings = requested[1:6]
    assert sum(bool(d.strip(b'\0')) for d in strings) >= 4, strings
    print('state 1 -> AOA: SCC/SCDM attach(3) -> 0xE53B0 -> tech 3, state 2')
    print(f'  strings={[d.rstrip(bytes(1)).decode("latin-1") for d in strings]}')
    print(f'  START=0x{controls[-1][1]:02x}')

    # Phase 3: real detach dispatch and AOAP state 3.
    detach = []
    L.record(uc, 0x51284, 1, detach)
    assert L.call(uc, 0x77D50 | 1, PORT1) == 0, 'detach dispatch failed'
    assert detach == [(PORT1,)], detach
    assert read_word(uc, TRANSPORT + 0x34) == 0, 'detach kept the AOAP handle'
    assert read_word(uc, TRANSPORT + 0x38) == 3, 'detach did not reach state 3'
    assert read_word(uc, 0xB7CE68) == 3, 'AOAP singleton did not reach state 3'
    print('detach: 0x77D50 -> 0x51284 -> 0xE58EC -> state 3')

    # Phase 4: accessory re-enumeration through the same fetch path.
    descriptors.clear()
    descriptors.update({0x0100: ACC_DEV, 0x0200: ACC_CFG})
    seen.clear()
    uc.mem_write(PORT2, bytes(0x600))
    write_words(uc, PORT2 + 8, DEV2, CFG2)
    uc.mem_write(PORT2 + 5, b'\x01')
    assert L.call(uc, 0x789D8 | 1, PORT2) == 0, 'accessory fetch failed'
    assert binds == [(0,), (0,)], binds
    assert attaches == [(PORT1,), (PORT2,)], attaches
    assert read_word(uc, TRANSPORT + 0x34) == 0xB7CE60, 'accessory handle missing'
    assert read_word(uc, TRANSPORT + 0x38) == 4, 'accessory attach did not reach state 4'
    assert read_word(uc, 0xB7CE60) == PORT2, 'AOAP singleton kept the old port'
    assert read_word(uc, 0xB7CE64) == 3, 'technology latch was not preserved'
    assert read_word(uc, 0xB7CE68) == 4, 'AOAP singleton did not reach state 4'
    assert uc.mem_read(0xB7CE6C, 1)[0] == 0x81, 'IN endpoint not discovered'
    assert uc.mem_read(0xB7CE6D, 1)[0] == 0x01, 'OUT endpoint not discovered'
    assert read_word(uc, 0xB7CE78) == CFG2 + 9, 'interface pointer not recorded'
    assert len(controls) == 7, 'accessory attach issued a control request'
    assert seen[:2] == [(0x0100, 18), (0x0200, 9)], seen
    assert (0x0200, 32) in seen, seen
    print('accessory attach: 0x789D8 -> 0x5116C -> 0xE569C -> state 4')
    print(f'  endpoints in=0x{uc.mem_read(0xB7CE6C, 1)[0]:02x} '
          f'out=0x{uc.mem_read(0xB7CE6D, 1)[0]:02x}')

    # Phase 5: state-4 helper, second record and detach.
    attach4, waits = [], []

    def stop_state4(core, address, _size, _user):
        if address in (0x4C2CC, 0xE3CC4, 0x4C538, 0xE3FD0):
            attach4.append((address, core.reg_read(UC_ARM_REG_R0),
                            core.reg_read(UC_ARM_REG_R1),
                            bytes(core.mem_read(TRANSPORT + 0x44, 0x2C))))
        elif address == 0x50E0 and core.reg_read(UC_ARM_REG_LR) == 0x50DB0:
            waits.append((core.reg_read(UC_ARM_REG_R0),
                          core.reg_read(UC_ARM_REG_R1),
                          read_word(core, TRANSPORT + 0x60),
                          read_word(core, TRANSPORT + 0x64)))
        elif address == 0x50DC8 and any(c[0] == 0x4C538 for c in attach4):
            core.emu_stop()

    uc.reg_write(UC_ARM_REG_R1, TRANSPORT)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    handle = uc.hook_add(UC_HOOK_CODE, stop_state4)
    try:
        uc.emu_start(0x50C84, RETURN, count=400000)
    finally:
        uc.hook_del(handle)

    assert [c[0] for c in attach4][:3] == [0x4C2CC, 0xE3CC4, 0x4C538], attach4
    assert 0xE3FD0 in [c[0] for c in attach4], attach4
    assert [c[1:3] for c in attach4[:3]] == [(3, TRANSPORT + 0x44)] * 3, attach4
    record = attach4[0][3]
    assert read_word(uc, TRANSPORT + 0x44) == 4, 'second record flag is not 4'
    assert int.from_bytes(record[0x14:0x18], 'big') == 0xB7CE60, record.hex()
    assert waits and waits[-1][:2] == (TRANSPORT + 0x110, 0xFFFFFFFF), waits
    assert waits[-1][2:] == (0, 3), waits
    assert read_word(uc, TRANSPORT + 0x64) == 0, 'detached technology not cleared'
    assert read_word(uc, TRANSPORT + 0x60) == 0, 'pending technology not cleared'
    print('state 4: 0x50C84 -> 0x4C2CC(3, ctx+0x44) -> 0xE3CC4 ->')
    print('  wait(ctx+0x110) -> 0x4C538 -> SCC/SCDM detach')

    print('PASS: wired attach -> AOA START -> detach -> accessory state 4')
    print('  boundaries: host completions 0x7AC10/0x7770E, RTOS waits,')
    print('  logging/name lookups, AOA buffer alloc, AOAP init seeds')


if __name__ == '__main__':
    main()
