"""Bounded v1.27 AA attach, session start, and ready/lost chain.

Five phases run on one core with stock code:

1. attach handler 0x5116C with synthetic descriptors and a stubbed
   GET_PROTOCOL (version 1) reply: AOAP state 1;
2. helper 0x50C84 state 1 with the real tech callback 0x2BF8, SCC_attached and
   SCDM_handle_attach: active tech 3, AOA enable accepted;
3. the event-4 status path: 0x274A -> SCC_start(3) -> SCDM_start(3) ->
   0xDAC18 (AA start body stubbed);
4. the engine ready timer callback 0x140D84: event 0x200 through 0xE4DF8 and
   the SCC status builder 0x4A570, delivered by the SCC worker case to the
   status callback 0x274A: AA flag set and app message 0x82;
5. the engine lost path 0x14069C: event 0x201 through the same chain: AA flag
   cleared and app message 0x203.

Boundaries stubbed: RTOS waits/locks, logging, name lookups, the message
allocator/enqueue, the timer registration APIs, and the queue send. Phone
negotiation, descriptor traffic and projection are not exercised.

Usage:
  python3 scripts/trace_aa_session.py [--main research/decoded/LSO1272/main_16.bin]
"""
from pathlib import Path
import argparse, sys

from unicorn import (Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB,
                     UC_MODE_BIG_ENDIAN, UC_HOOK_CODE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC)

CTX = 0xC10000          # [0xB1EFC8], the 0x134-byte transport context
DEV = 0xC20000
CFG = 0xC30000
IFD = 0xC40000
RECORD = 0xC50000       # [0x3FEEC0], the attach record used by 0x2BF8
SCDM = 0xC60000         # [0xB7CE5C], the SCDM singleton
ARENA = 0xC70000
SCDM_CTX = 0xC80000     # SCDM status context used by the engine
START_SCDM = 0xCB0000   # SCDM context for the event-4 start path
TECH_REC = 0xC90000     # attach record copied into the SCC status message
DATA = 0xCA0000         # bytes dumped by the status callback
MSG_HANDLE = 0xD80000   # synthetic message handle from the allocator stub
MSG = 0xD90000          # the message struct behind the handle
STACK = 0xF80000
RETURN = 0xFFF000


def write_words(uc: Uc, address: int, *values: int) -> None:
    uc.mem_write(address, b''.join(v.to_bytes(4, 'big') for v in values))


def read_word(uc: Uc, address: int) -> int:
    return int.from_bytes(uc.mem_read(address, 4), 'big')


def arm_return(uc: Uc, address: int, value: int) -> None:
    uc.mem_write(address, b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'
                 + value.to_bytes(4, 'big'))


def thumb_zero(uc: Uc, address: int) -> None:
    uc.mem_write(address, b'\x20\x00\x47\x70')


def call(uc: Uc, entry: int, args: tuple = (), count: int = 200000) -> int:
    for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                           UC_ARM_REG_R3), args):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    uc.emu_start(entry, RETURN, count=count)
    return uc.reg_read(UC_ARM_REG_R0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', default='research/decoded/LSO1272/main_16.bin')
    args = ap.parse_args()
    image = Path(args.main).read_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0, 0x1000000)
    uc.mem_write(0, image + bytes(0x1000000 - len(image)))
    uc.mem_write(RETURN, (0xEAFFFFFE).to_bytes(4, 'big'))

    # Boundaries shared by all phases.
    arm_return(uc, 0xE0840, 0)               # logging
    for address in (0xD8AF0, 0xD64F4, 0xD6578, 0xE0AA4, 0xE0938, 0xE4484):
        arm_return(uc, address, 0)           # name lookups, dup, alloc
    thumb_zero(uc, 0x50E0)                   # event wait
    thumb_zero(uc, 0x5100)                   # lock release
    arm_return(uc, 0xE53B0, 0)               # AOAP START accepted
    arm_return(uc, 0xD6E28, MSG_HANDLE)      # message allocation
    arm_return(uc, 0x49FB8, 0)               # message enqueue
    thumb_zero(uc, 0x48DC4)                  # byte dump helper
    thumb_zero(uc, 0x7ED4)                   # replay helper
    thumb_zero(uc, 0x2D9E8)                  # app message send

    sends, messages = [], []
    uc.hook_add(UC_HOOK_CODE, lambda c, a, s, u:
                (messages.append(c.reg_read(UC_ARM_REG_R0)) if a == 0x49FB8
                 else None))
    uc.hook_add(UC_HOOK_CODE, lambda c, a, s, u:
                (sends.append(tuple(c.reg_read(r) for r in
                                    (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                     UC_ARM_REG_R2, UC_ARM_REG_R3)))
                 if a == 0x2D9E8 else None))
    uc.mem_write(MSG_HANDLE, MSG.to_bytes(4, 'big'))

    problems = []

    # Phase 1: attach handler with a synthetic GET_PROTOCOL reply.
    uc.mem_write(0x7770E, bytes.fromhex('2001700820004770'))
    write_words(uc, 0xB1EFC8, CTX)
    uc.mem_write(CTX + 4, b'\x01')
    write_words(uc, CTX + 8, DEV, CFG, IFD)
    uc.mem_write(DEV, bytes(18))
    uc.mem_write(DEV + 8, b'\xe8\x04')       # non-AOA vendor: slow path
    uc.mem_write(DEV + 10, b'\x11\x22')
    uc.mem_write(CFG, bytes.fromhex('090220000101008032'))
    uc.mem_write(IFD, bytes.fromhex('090400000206010100'))
    write_words(uc, 0xB7CE60, 0, 0, 0, 0, 0, 0, 0, 0)
    write_words(uc, 0xB6CDD8, ARENA, ARENA + 0x10000)

    attach_calls = []
    uc.hook_add(UC_HOOK_CODE, lambda c, a, s, u: attach_calls.append(
        (c.reg_read(UC_ARM_REG_R2), c.reg_read(UC_ARM_REG_R3)))
        if a == 0x7770E else None)
    if call(uc, 0x5116C, (CTX,)) != 0:
        problems.append('0x5116C did not succeed')
    if read_word(uc, CTX + 0x34) != 0xB7CE60:
        problems.append('AOAP handle was not stored at ctx+0x34')
    if read_word(uc, CTX + 0x38) != 1:
        problems.append('AOAP state 1 was not stored at ctx+0x38')
    if [(r2, r3) for r2, r3 in attach_calls] != [(0xC0, 0x33)]:
        problems.append(f'GET_PROTOCOL request {attach_calls}')

    # Phase 2: one state-1 pass of the helper.
    write_words(uc, CTX + 0x5C, 0x2BF9)      # technology callback (Thumb)
    write_words(uc, CTX + 0x60, 0, 0)
    write_words(uc, 0x3FEEC0, RECORD)
    write_words(uc, RECORD, 0)
    write_words(uc, 0xB7CE5C, SCDM)
    write_words(uc, SCDM + 0x5C, 0, 0)
    calls, aoa, returns = [], [], {}
    stopped = [False]

    def hook(core, address, _size, _user):
        if address == 0x50CAC and aoa:
            stopped[0] = True
            core.emu_stop()
        elif address == 0x2BF8:
            calls.append(('tech_callback', address))
        elif address in (0x4C2CC, 0xE3CC4):
            calls.append((address, core.reg_read(UC_ARM_REG_R0),
                          core.reg_read(UC_ARM_REG_R1)))
        elif address == 0xE53B0:
            aoa.append((core.reg_read(UC_ARM_REG_R0),
                        core.reg_read(UC_ARM_REG_R1)))
        elif address == 0x50CFC:
            returns['aoap_enable'] = core.reg_read(UC_ARM_REG_R0)
        elif address == 0x2C0E:
            returns['scc_attached'] = core.reg_read(UC_ARM_REG_R0)

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_R1, CTX)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    try:
        uc.emu_start(0x50C84, RETURN, count=100000)
    except UcError as exc:
        raise SystemExit(f'0x50C84: {exc} at {uc.reg_read(UC_ARM_REG_PC):#x}')

    if not stopped[0]:
        problems.append('helper did not stop after one state-1 pass')
    if len(calls) < 3 or calls[0][0] != 'tech_callback' \
            or calls[1][0] != 0x4C2CC or calls[2][0] != 0xE3CC4:
        problems.append(f'call order {calls}')
    elif calls[1][1:] != (3, RECORD) or calls[2][1:] != (3, RECORD):
        problems.append(f'attach arguments {calls[1:3]}')
    if aoa != [(0xB7CE60, 3)]:
        problems.append(f'AOAP enable args {aoa}')
    if returns.get('aoap_enable') != 0 or returns.get('scc_attached') != 0:
        problems.append(f'returns {returns}')
    if read_word(uc, RECORD) != 4:
        problems.append('attach record flag is not 4')
    if read_word(uc, SCDM + 0x30) != 3:
        problems.append('SCDM active tech is not 3')

    # Phase 2.5: the event-4 start path reaches SCC_start/SCDM_start/0xDAC18.
    arm_return(uc, 0xDAC18, 0)               # AA start body boundary
    write_words(uc, 0xB7CE5C, START_SCDM)
    write_words(uc, START_SCDM, 0, 0, 0, 0, 0, 0, 0, 0)
    write_words(uc, START_SCDM + 0x38, 1)
    write_words(uc, START_SCDM + 0x5C, 1)
    write_words(uc, RECORD + 0x18, 3)       # technology 3 in the status record
    start_calls = []
    for address in (0x4C6C0, 0xE47DC, 0xDAC18):
        record = (lambda target: lambda c, a, s, u:
                  start_calls.append((target, c.reg_read(UC_ARM_REG_R0),
                                      c.reg_read(UC_ARM_REG_R1)))
                  if a == target else None)(address)
        uc.hook_add(UC_HOOK_CODE, record, begin=address, end=address)
    uc.reg_write(UC_ARM_REG_R0, RECORD)
    uc.reg_write(UC_ARM_REG_R1, 4)
    uc.reg_write(UC_ARM_REG_R2, RECORD)
    uc.reg_write(UC_ARM_REG_R3, 0)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    uc.emu_start(0x274A | 1, RETURN, count=200000)
    if not any(c[0] == 0x4C6C0 and c[1] == 3 for c in start_calls):
        problems.append('event 4 did not call SCC_start(3)')
    if not any(c[0] == 0xE47DC and c[1] == 3 for c in start_calls):
        problems.append('event 4 did not call SCDM_start(3)')
    if not any(c[0] == 0xDAC18 for c in start_calls):
        problems.append('event 4 did not reach the AA start body 0xDAC18')
    write_words(uc, 0xB190AC + 0x14, 0)
    write_words(uc, 0xB190AC + 0x70, 0)

    # Phase 3 and 4: engine ready timer and lost path through the SCC worker.
    write_words(uc, 0xB1EBCC + 0x174, 1)     # builder gate
    write_words(uc, 0xB1EBCC + 0x188, 0x274B)  # status callback (Thumb)
    write_words(uc, 0xB1EBCC + 0x1E8, 0)
    write_words(uc, 0xB7CE5C, SCDM_CTX)
    write_words(uc, SCDM_CTX + 0x24, 0)
    write_words(uc, SCDM_CTX + 0x38, TECH_REC)
    uc.mem_write(TECH_REC, bytes(0x40))
    write_words(uc, TECH_REC + 0x10, DATA)
    uc.mem_write(DATA, b'1234567890abcdef1234567890abcdef')
    write_words(uc, 0xC97094 + 0x220, SCDM_CTX)  # engine status context
    write_words(uc, 0xC97094 + 0x21C, 0, 0)

    def run_worker() -> None:
        call(uc, 0x4D4BC, (MSG_HANDLE,))

    messages.clear()
    uc.mem_write(MSG, bytes(0x60))
    if call(uc, 0x140D84) != 0:
        problems.append('ready timer callback returned nonzero')
    if read_word(uc, 0xC97094 + 0x21C) != 1:
        problems.append('ready flag 0x21C was not set')
    if messages != [MSG_HANDLE]:
        problems.append(f'ready message handles {messages}')
    if read_word(uc, MSG) != 5 or read_word(uc, MSG + 0xC) != 0x200 \
            or read_word(uc, MSG + 8) != 3:
        problems.append('ready message fields are not (5, 0x200, 3)')
    run_worker()
    if read_word(uc, 0xB190AC + 0x14) != 1:
        problems.append('AA ready flag was not set by the delivered event')
    if sends != [(0x82, 1, 1, 0xF)]:
        problems.append(f'ready app messages {sends}')

    sends.clear()
    messages.clear()
    uc.mem_write(MSG, bytes(0x60))
    if call(uc, 0x14069C) != 0:
        problems.append('lost path returned nonzero')
    if read_word(uc, 0xC97094 + 0x21C) != 0:
        problems.append('ready flag 0x21C was not cleared')
    if read_word(uc, MSG + 0xC) != 0x201:
        problems.append('lost message event is not 0x201')
    run_worker()
    if read_word(uc, 0xB190AC + 0x14) != 0:
        problems.append('AA ready flag was not cleared by the lost event')
    if sends != [(0x203, 1, 0, 0)]:
        problems.append(f'lost app messages {sends}')

    if problems:
        print('FAIL:')
        for p in problems:
            print('  ' + p)
        sys.exit(1)

    print(f'OK: stock v1.27 ({args.main}) AA attach, session, ready and lost')
    print('  attach: 0x5116C -> GET_PROTOCOL(0xC0, 0x33) -> state 1')
    print('  state 1: 0x50C84 -> 0x2BF8 -> SCC_attached(3) ->')
    print('  SCDM_handle_attach(3) -> AOAP enable(0xB7CE60, 3)')
    print('  start: 0x274A event 4 -> SCC_start(3) -> SCDM_start(3) -> 0xDAC18')
    print('  ready: 0x140D84 -> 0xE4DF8 -> 0x4A570 message (5, 0x200, 3)')
    print('  -> SCC worker -> 0x274A: AA flag +0x14 = 1, app message 0x82')
    print('  lost: 0x14069C -> 0x201 -> 0x274A: flag = 0, app message 0x203')
    print('  boundary: phone negotiation, descriptor traffic and projection')


if __name__ == '__main__':
    main()
