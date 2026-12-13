"""Bounded v1.27 USB registry, status callback and projection checks.

Fixtures inject RAM state and replace selected callees, including SCC_start
and the final projection resource handler. This is not a boot or USB test.

Usage:
  python3 scripts/trace_stock_aa.py [--main research/decoded/LSO1272/main_16.bin]
"""
from pathlib import Path
import argparse, sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB, UC_MODE_BIG_ENDIAN
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                               UC_ARM_REG_R7, UC_ARM_REG_LR, UC_ARM_REG_PC,
                               UC_ARM_REG_SP)

CALLBACK = 0x274A
SCC_START = 0x4C6C0
SCC_FLAG = 0xB190AC       # +0x70 CarPlay, +0x14 Android Auto state
AA_CTX_EVENT = 0x3FEEC4
USB_SETTER_BLOCK = 0x2AA74
USB_SETTER_END = 0x2AAAE
USB_MANAGER = 0xB0FAE0
USB_BIND_SLOT = USB_MANAGER + 0x38
USB_TASK_STATE = 0xB0FBF8
RETURN_SENTINEL = 0xBFE000
STACK = 0xBFF000
STATUS = 0x8100
FAKE_CTX = 0x8200
TASK = 0x8300
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)


def load_image(path: Path) -> bytearray:
    image = bytearray(path.read_bytes())
    image.extend(b'\0' * (0xC00000 - len(image)))
    return image


def thumb_call(uc: Uc, addr: int) -> None:
    uc.mem_write(addr, b'\x47\x70')  # bx lr


def arm_ret(uc: Uc, addr: int, value: int) -> None:
    # ldr r0, [pc, #0] / bx lr / <value>: unconditional for any return value.
    uc.mem_write(addr, b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'
                 + value.to_bytes(4, 'big'))


def new_core(image: bytearray, scc_ret: int) -> Uc:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0x0, 0xC00000)
    uc.mem_write(0, bytes(image))
    for addr in (0x7F86, 0x525A, 0x7ED4, 0x2D9E8):
        thumb_call(uc, addr)
    arm_ret(uc, SCC_START, scc_ret)
    uc.mem_write(RETURN_SENTINEL, (0xEAFFFFFE).to_bytes(4, 'big'))
    return uc


def check_registration(image: bytearray) -> list[str]:
    uc = new_core(image, 0)
    uc.reg_write(UC_ARM_REG_R7, TASK)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.mem_write(TASK + 0x18, b'\0\0\0\0')
    uc.mem_write(TASK + 0x28, b'\0\0\0\0')
    try:
        uc.emu_start(USB_SETTER_BLOCK | 1, USB_SETTER_END, count=200)
    except UcError as exc:
        return [f'registration emulation failed: {exc}']
    got = int.from_bytes(uc.mem_read(USB_BIND_SLOT, 4), 'big')
    state = int.from_bytes(uc.mem_read(USB_TASK_STATE, 4), 'big')
    problems = []
    if uc.reg_read(UC_ARM_REG_PC) != USB_SETTER_END:
        problems.append('USB setter block did not reach its end')
    if got != 0x51364:
        problems.append(f'bind slot is {got:#x}, expected 0x51364')
    if state != 1:
        problems.append(f'USB task state is {state}, expected 1')
    return problems


def call(uc: Uc, entry: int, *args: int) -> int:
    for reg, value in zip(ARGS, args):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    try:
        uc.emu_start(entry, RETURN_SENTINEL, count=5000)
    except UcError as exc:
        raise SystemExit(f'entry {entry:#x}: {exc} at '
                         f'{uc.reg_read(UC_ARM_REG_PC):#x}')
    assert uc.reg_read(UC_ARM_REG_PC) == RETURN_SENTINEL, f'{entry:#x} did not return'
    return uc.reg_read(UC_ARM_REG_R0)


def read_word(uc: Uc, addr: int) -> int:
    return int.from_bytes(uc.mem_read(addr, 4), 'big')


def write_words(uc: Uc, addr: int, *values: int) -> None:
    uc.mem_write(addr, b''.join(value.to_bytes(4, 'big') for value in values))


def record_args(uc: Uc, address: int, count: int, calls: list) -> None:
    uc.hook_add(UC_HOOK_CODE, lambda core, *_: calls.append(
        tuple(core.reg_read(reg) for reg in ARGS[:count])),
        begin=address, end=address)


def status_event(uc: Uc, tech: int, event: int) -> None:
    uc.mem_write(STATUS, bytes(0x100))
    write_words(uc, STATUS + 0x18, tech)
    call(uc, CALLBACK | 1, FAKE_CTX, event, STATUS, 0)


def check_registry(image: bytearray) -> None:
    uc = new_core(image, 0)
    registry = 0xB6CAE0
    failure = 0x80000000
    entry = bytes.fromhex('ffff0000 0005116c 00051284 0005135c')
    write_words(uc, 0xB1EFC8, FAKE_CTX)
    write_words(uc, FAKE_CTX + 0x64, 0)
    arm_ret(uc, 0xE0840, 0)  # logging
    results = []
    record_args(uc, 0x513B0, 1, results)  # actual result from usbdiHostBind

    assert read_word(uc, 0x40152C) == 0xFFFFFFFB
    call(uc, 0x51364)
    assert results == [(failure,)]
    assert call(uc, 0x76F6F) == 0
    assert bytes(uc.mem_read(registry, 0xA0)) == bytes(0xA0)
    for _ in range(11):
        call(uc, 0x51364)
    assert results == [(failure,)] + [(0,)] * 10 + [(failure,)]
    assert bytes(uc.mem_read(registry, 0xA0)) == entry * 10
    assert call(uc, 0x76F6F) == 0
    assert bytes(uc.mem_read(registry, 0xA0)) == bytes(0xA0)

    # Exercise the stock dispatcher with an in-memory interface and no USB I/O.
    for addr in (0x7909C, 0x7E076):
        uc.mem_write(addr, b'\x20\x00\x47\x70')  # force unrelated dispatch gates off
    write_words(uc, TASK + 8, 0x8400)
    write_words(uc, TASK + 0x10, 0x8500)
    write_words(uc, 0x40152C + 4, 0, 0)  # no secondary interfaces
    uc.mem_write(0x8400, bytes(0x20))
    uc.mem_write(0x8500, bytes.fromhex('09 04 00 00 02 ff 42 01 00'))
    arm_ret(uc, 0x51284, 0)  # AOAP detach callback
    attaches = []
    record_args(uc, 0x51284, 1, attaches)
    write_words(uc, USB_TASK_STATE, 1)
    assert call(uc, 0x77D51, TASK) == failure
    assert not attaches
    call(uc, 0x51364)
    assert results[-1] == (0,)
    write_words(uc, USB_TASK_STATE, 0)
    assert call(uc, 0x77D51, TASK) == failure
    assert not attaches
    write_words(uc, USB_TASK_STATE, 1)
    assert call(uc, 0x77D51, TASK) == 0
    assert attaches == [(TASK,)]


def check_projected_ui(image: bytearray) -> None:
    uc = new_core(image, 0)
    ui_state = 0xB7BE28
    for addr, result in ((0xE0840, 0), (0xE32B0, 3), (0x4F7E8, 1),
                         (0x254324, 0), (0x13AEE0, 0)):
        arm_ret(uc, addr, result)
    thumb_call(uc, 0x50E0)
    write_words(uc, 0xB1EBCC + 0x80, STATUS, 4)
    uc.mem_write(STATUS, bytes(image[0x27B6A0:0x27B6B0]))
    resource_calls = []
    record_args(uc, 0x13AEE0, 3, resource_calls)
    write_words(uc, ui_state + 0x14, 0xFFFFFFFF, 0, 0, 0)
    call(uc, 0x4C7F4, 3)
    assert not resource_calls and read_word(uc, ui_state + 0x14) == 0xFFFFFFFF
    write_words(uc, ui_state + 0x20, 1)
    call(uc, 0x4C7F4, 3)
    assert not resource_calls and read_word(uc, ui_state + 0x14) == 3
    write_words(uc, ui_state + 0x18, 1)
    call(uc, 0x4C7F4, 1)  # valid range, absent from stock list
    assert not resource_calls
    call(uc, 0x4C7F4, 3)
    call(uc, 0x4C7F4, 4)
    assert resource_calls == [(0x10001, 1, 0), (0x10001, 0, 0)] * 2


def check_presentation(image: bytearray) -> list[str]:
    """Run the AA-ready event on the patched image and check the UI order."""
    uc = new_core(image, 0)
    uc.mem_write(0xD9A60, (0xE12FFF1E).to_bytes(4, 'big'))  # bx lr (ARM)
    order = []
    seen = {}

    def hook(uc, address, size, user):
        if address == 0x7ED4:
            order.append('replay')
        elif address == 0xD9A60:
            order.append('post')
            seen['id'] = uc.reg_read(UC_ARM_REG_R0)
            seen['arg'] = uc.reg_read(UC_ARM_REG_R1)
            seen['flag'] = read_word(uc, SCC_FLAG + 0x14)

    uc.hook_add(UC_HOOK_CODE, hook)
    status_event(uc, 3, 0x200)
    problems = []
    if order != ['replay', 'post']:
        problems.append(f'UI order {order}, expected replay then post')
    if seen.get('id') != 3 or seen.get('arg') != 0:
        problems.append(f'UI args ({seen.get("id")}, {seen.get("arg")}), '
                        f'expected (3, 0)')
    if seen.get('flag') != 1:
        problems.append(f'AA flag at post is {seen.get("flag")}, expected 1')
    return problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', default='research/decoded/LSO1272/main_16.bin')
    ap.add_argument('--full', action='store_true',
                    help='also run the AA-ready presentation check on the '
                         'patched image')
    args = ap.parse_args()
    image = load_image(Path(args.main))

    problems = check_registration(image)
    check_registry(image)
    check_projected_ui(image)

    cases = [
        # tech, event, scc_ret, expected flag (offset, value), expected calls
        (2, 4, 0, (0x70, 1), [(2, FAKE_CTX)], 'CarPlay start success'),
        (2, 4, 0xFFFFFFF9, (0x70, 0), [(2, FAKE_CTX)], 'CarPlay start failure'),
        (3, 4, 0, (0x70, 0), [(3, FAKE_CTX)], 'AA start success'),
        (3, 4, 0xFFFFFFF9, (0x70, 0), [(3, FAKE_CTX)], 'AA start failure'),
        (3, 0x200, 0, (0x14, 1), [], 'AA session ready'),
        (3, 0x201, 0, (0x14, 0), [], 'AA session lost'),
    ]
    rows = []
    for tech, event, ret, (off, want), want_calls, label in cases:
        uc = new_core(image, ret)
        calls = []
        record_args(uc, SCC_START, 2, calls)
        status_event(uc, tech, event)
        got = read_word(uc, SCC_FLAG + off)
        ctx_event = read_word(uc, AA_CTX_EVENT)
        if calls != want_calls:
            problems.append(f'{label}: SCC_start calls '
                            f'{[(t, hex(c)) for t, c in calls]}, expected '
                            f'{[(t, hex(c)) for t, c in want_calls]}')
        if got != want:
            problems.append(f'{label}: flag +{off:#x} is {got:#x}, '
                            f'expected {want:#x}')
        if tech == 3 and event == 4 and ctx_event != 4:
            problems.append(f'{label}: AA ctx event is {ctx_event:#x}, '
                            f'expected 4')
        rows.append((label, calls, off, got))

    uc = new_core(image, 0)
    uc.mem_write(0x2D9E8, bytes(image[0x2D9E8:0x2D9EA]))
    uc.mem_write(0x54C0, b'\x20\x00\x47\x70')  # accept queue send
    app_events = []
    queued = []
    record_args(uc, 0x2D9E8, 4, app_events)

    def record_message(core, *_):
        queue, message, size = (core.reg_read(reg) for reg in ARGS[:3])
        queued.append((queue, size, read_word(core, message),
                       core.mem_read(message + 4, 1)[0],
                       read_word(core, message + 8), read_word(core, message + 12)))

    uc.hook_add(UC_HOOK_CODE, record_message, begin=0x54C0, end=0x54C0)
    for event, ready in ((4, 0), (0x200, 1), (0x200, 1), (0x201, 0), (0x201, 0)):
        status_event(uc, 3, event)
        assert read_word(uc, SCC_FLAG + 0x14) == ready
        assert read_word(uc, SCC_FLAG + 0x70) == 0
    assert app_events == [(0x82, 1, 1, 0xF)] * 2 + [(0x203, 1, 0, 0)] * 2
    assert queued == ([(0xB7A894, 16, 0x82, 1, 0, 0xF)] * 2
                      + [(0xB7A894, 16, 0x203, 1, 0, 0)] * 2)

    if args.full:
        problems += check_presentation(
            load_image(Path('research/poc/main_aafull.bin')))

    if problems:
        print('FAIL:')
        for p in problems:
            print('  ' + p)
        sys.exit(1)

    print(f'OK: stock v1.27 ({args.main})')
    print(f'  registration: {USB_SETTER_BLOCK:#x}-{USB_SETTER_END:#x} writes '
          f'0x51364 to the manager slot 0x{USB_BIND_SLOT:X} and sets the task '
          f'state')
    print('  host registry: rejects before init/full, accepts after init,')
    print('  duplicates consume slots, reinit clears, seeded dispatch calls AOAP stub')
    for label, calls, off, got in rows:
        called = ', '.join(f'{t}:{c:#x}' for t, c in calls) or 'none'
        print(f'  {label:24} SCC_start={called:20} flag+{off:#x}={got}')
    print('  first divergence: tech 2 start success sets +0x70; tech 3 start')
    print('  success leaves both checked flags clear in the pending case')
    print('  AA ready/lost: repeated events set/clear +0x14 and submit 0x82/0x203')
    print('  stock UI: rejects unregistered id, defers when gated,')
    print('  ids 3 and 4 reach the mocked resource handler with resource 0x10001')
    if args.full:
        print('  historical wrapper: AA-ready sets +0x14, calls mocked 0x7ED4')
        print('  then mocked 0xD9A60(3, 0) (patched image)')


if __name__ == '__main__':
    main()
