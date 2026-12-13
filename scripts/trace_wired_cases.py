"""Wired USB edge cases for stock LSO1272 v1.27.

Three cases on fresh cores, using the real 0x789D8 fetch and 0x5116C attach:

1. A device that matches the AOA vendor but re-enumerates with a normal-mode
   product id (0x4EE7) while the technology latch is 3: 0xE569C takes the
   GET_PROTOCOL path and records state 1, not state 4.
2. Attach, detach (0x77D50 -> 0x51284) and re-attach with the same descriptors:
   the manager slot survives, one AA entry remains, and the second attach
   returns state 1 again.
3. A failed GET_PROTOCOL reply through the same fetch leaves state 0 while the
   AA entry remains bound.

Synthetic boundaries: host completions 0x7AC10/0x7770E, RTOS waits, logging,
AOA buffer allocation, and the AOAP technology latch. No phone.

Usage:
  python3 scripts/trace_wired_cases.py
"""
from pathlib import Path
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                               UC_ARM_REG_SP)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import trace_usb_cases as C
import trace_usb_lifecycle as L
import trace_wired_attach as W

TRANSPORT = W.TRANSPORT
PORT = W.PORT1
DEV, CFG = W.DEV1, W.CFG1
AOA_BUF = W.AOA_BUF
NORMAL_DEV = bytes.fromhex('1201000200000040d118e74e000000010102')


def prepared_core(image):
    uc = C.new_host(image, 0)
    assert C.init_host(uc) == 0
    C.assert_host_registry(uc, 0)
    for address in (0xD8AF0, 0xD64F4, 0xD6578, 0xE0AA4, 0xE0938, 0xE4484):
        L.arm_ret(uc, address, 0)
    L.thumb_zero(uc, 0x50E0)
    L.thumb_zero(uc, 0x5100)
    L.thumb_zero(uc, 0x2D9E8)
    uc.hook_add(UC_HOOK_CODE,
                lambda c, a, s, u: (
                    c.reg_write(UC_ARM_REG_R0, AOA_BUF),
                    c.reg_write(UC_ARM_REG_PC, c.reg_read(UC_ARM_REG_LR)))
                if a == 0x7917E else None, begin=0x7917E, end=0x7917E)
    descriptors = {}
    L.descriptor_completion(uc, descriptors)
    # Host enumeration input: port+4 is the interface index 0x78A90 assigns;
    # mark it just before the attach dispatch, as in trace_wired_attach.py.
    uc.hook_add(UC_HOOK_CODE,
                lambda c, a, s, u: c.mem_write(
                    c.reg_read(UC_ARM_REG_R4) + 4, b'\x01'),
                begin=0x78A86, end=0x78A86)
    return uc, descriptors


def add_protocol(core, fail=False):
    def hook(c, a, s, u):
        if a != 0x7770E:
            return
        sp = c.reg_read(UC_ARM_REG_SP)
        length = int.from_bytes(c.mem_read(sp + 8, 4), 'big')
        out = int.from_bytes(c.mem_read(sp + 12, 4), 'big')
        if (c.reg_read(UC_ARM_REG_R2), c.reg_read(UC_ARM_REG_R3)) == (0xC0, 0x33):
            if fail:
                c.reg_write(UC_ARM_REG_R0, 0xFFFFFFFF)
                c.reg_write(UC_ARM_REG_PC, c.reg_read(UC_ARM_REG_LR))
                return
            c.mem_write(c.reg_read(UC_ARM_REG_R1), b'\x01')
            if out:
                c.mem_write(out, (1).to_bytes(4, 'big'))
        elif out:
            c.mem_write(out, length.to_bytes(4, 'big'))
        c.reg_write(UC_ARM_REG_R0, 0)
        c.reg_write(UC_ARM_REG_PC, c.reg_read(UC_ARM_REG_LR))
    core.hook_add(UC_HOOK_CODE, hook, begin=0x7770E, end=0x7770E)


def fetch(core, descriptors, port, dev, cfg, wanted):
    descriptors.clear()
    descriptors.update(wanted)
    L.prepare_bind(core)
    L.write_words(core, L.CTX_GLOBAL, TRANSPORT)
    for address in C.FETCH_GATES:
        L.thumb_zero(core, address)
    core.mem_write(port, bytes(0x600))
    L.write_words(core, port + 8, dev, cfg)
    core.mem_write(port + 5, b'\x01')
    return L.call(core, 0x789D8 | 1, port)


def main():
    image = L.load_image(ROOT / 'research/decoded/LSO1272/main_16.bin')

    # Case 1: normal-mode product id after the AOA technology latch is set.
    uc, descriptors = prepared_core(image)
    add_protocol(uc)
    L.write_words(uc, PORT + 8, DEV, CFG)
    L.write_words(uc, 0xB7CE60, PORT)
    L.write_words(uc, 0xB7CE60 + 4, 3)      # technology latch, fixture input
    attaches = []
    L.record(uc, 0x5116C, 1, attaches)
    assert fetch(uc, descriptors, PORT, DEV, CFG,
                 {0x0100: NORMAL_DEV, 0x0200: W.PHONE_CFG}) == 0
    assert attaches == [(PORT,)], attaches
    assert L.read_word(uc, TRANSPORT + 0x38) == 1, 'normal mode did not stay at state 1'
    assert L.read_word(uc, 0xB7CE60 + 8) == 1, 'singleton left state 1'
    print('normal-mode re-enumeration after tech latch 3: state 1, not state 4')

    # Case 2: attach, detach, and retry on the same core.
    uc, descriptors = prepared_core(image)
    add_protocol(uc)
    binds, attaches = [], []
    L.record(uc, 0x513B0, 1, binds)
    L.record(uc, 0x5116C, 1, attaches)
    assert fetch(uc, descriptors, PORT, DEV, CFG,
                 {0x0100: W.PHONE_DEV, 0x0200: W.PHONE_CFG}) == 0
    assert L.read_word(uc, TRANSPORT + 0x38) == 1
    detach = []
    L.record(uc, 0x51284, 1, detach)
    assert L.call(uc, 0x77D50 | 1, PORT) == 0
    assert detach == [(PORT,)], detach
    assert L.read_word(uc, TRANSPORT + 0x34) == 0
    assert L.aa_entry(uc) is not None
    assert fetch(uc, descriptors, PORT, DEV, CFG,
                 {0x0100: W.PHONE_DEV, 0x0200: W.PHONE_CFG}) == 0
    assert binds == [(0,), (0,)], binds
    assert attaches == [(PORT,), (PORT,)], attaches
    assert L.read_word(uc, TRANSPORT + 0x38) == 1
    assert sum(1 for e in L.entries(uc) if e[:2] == b'\xff\xff') == 1
    print('detach then retry: state 1 again, one AA entry, bind/attach repeated')

    # Case 3: the protocol reply fails through the same wired fetch.
    uc, descriptors = prepared_core(image)
    add_protocol(uc, fail=True)
    assert fetch(uc, descriptors, PORT, DEV, CFG,
                 {0x0100: W.PHONE_DEV, 0x0200: W.PHONE_CFG}) == 0
    assert L.read_word(uc, TRANSPORT + 0x38) == 0, 'failed negotiation set a state'
    assert L.aa_entry(uc) is not None
    print('failed GET_PROTOCOL through the fetch: state 0, AA entry present')

    print('PASS: wired normal-mode, detach/retry and failed-negotiation cases')


if __name__ == '__main__':
    main()
