"""Gate 2 stock-code cases for Sony XAV-AX1000 v1.27.

Only RTOS/queue/timer, USB control-transfer, AOA START, logging, and app-message
boundaries are synthetic. Run with:
  python3 .scratch/gate2_state_cases.py
"""
from hashlib import sha256
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB
from unicorn import UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R7,
    UC_ARM_REG_SP,
)


IMAGE = Path("research/decoded/LSO1272/main_16.bin")
IMAGE_SHA256 = "c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0"
RETURN, STACK = 0xFFF000, 0xF80000
CTX, DEV, CFG, IFD = 0xC10000, 0xC20000, 0xC30000, 0xC40000
RECORD, SCDM, ARENA = 0xC50000, 0xC60000, 0xC70000
SCDM_CTX, TECH_REC, DATA = 0xC80000, 0xC90000, 0xCA0000
START_SCDM = 0xCB0000
SERVICE, SERVICE_CFG, PROTOCOL = 0xCC0000, 0xCD0000, 0xCE0000
CALLBACK, ENVELOPE, PAYLOAD, LOCK = 0xCE1000, 0xCE2000, 0xCE3000, 0xCE4000
MSG_HANDLE, MSG, STATUS = 0xD80000, 0xD90000, 0xDA0000
FAKE_CTX = 0xDB0000
ENGINE = 0xC97094


def new_core() -> Uc:
    image = IMAGE.read_bytes()
    assert sha256(image).hexdigest() == IMAGE_SHA256, f"unexpected firmware image: {IMAGE}"
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0, 0x1000000)
    uc.mem_write(0, image + bytes(0x1000000 - len(image)))
    uc.mem_write(RETURN, (0xEAFFFFFE).to_bytes(4, "big"))
    for address in (0xE0840, 0xD8AF0, 0xD64F4, 0xD6578, 0xE0AA4,
                    0xE0938, 0xE4484):
        arm_return(uc, address, 0)
    thumb_zero(uc, 0x50E0)
    thumb_zero(uc, 0x5100)
    arm_return(uc, 0xE53B0, 0)  # synthetic AOA START completion
    thumb_zero(uc, 0x2D9E8)
    return uc


def write_words(uc: Uc, address: int, *values: int) -> None:
    uc.mem_write(address, b"".join(v.to_bytes(4, "big") for v in values))


def read_word(uc: Uc, address: int) -> int:
    return int.from_bytes(uc.mem_read(address, 4), "big")


def arm_return(uc: Uc, address: int, value: int) -> None:
    uc.mem_write(
        address,
        bytes.fromhex("e59f0000 e12fff1e") + (value & 0xFFFFFFFF).to_bytes(4, "big"),
    )


def thumb_zero(uc: Uc, address: int) -> None:
    uc.mem_write(address, bytes.fromhex("2000 4770"))


def call(uc: Uc, entry: int, args: tuple[int, ...] = (), count: int = 300000) -> int:
    for reg, value in zip(
        (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args
    ):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    uc.emu_start(entry, RETURN, count=count)
    assert uc.reg_read(UC_ARM_REG_PC) == RETURN, f"{entry:#x} did not return"
    return uc.reg_read(UC_ARM_REG_R0)


def setup_attach(uc: Uc) -> None:
    uc.mem_write(0x7770E, bytes.fromhex("2001 7008 2000 4770"))
    write_words(uc, 0xB1EFC8, CTX)
    uc.mem_write(CTX + 4, b"\x01")
    write_words(uc, CTX + 8, DEV, CFG, IFD)
    uc.mem_write(DEV, bytes(18))
    uc.mem_write(DEV + 8, b"\xe8\x04")
    uc.mem_write(DEV + 10, b"\x11\x22")
    uc.mem_write(CFG, bytes.fromhex("090220000101008032"))
    uc.mem_write(IFD, bytes.fromhex("090400000206010100"))
    write_words(uc, 0xB7CE60, 0, 0, 0, 0, 0, 0, 0, 0)
    write_words(uc, 0xB6CDD8, ARENA, ARENA + 0x10000)


def check_failed_negotiation() -> None:
    uc = new_core()
    setup_attach(uc)
    uc.mem_write(0x7770E, bytes.fromhex("2001 4770"))  # GET_PROTOCOL transfer error
    requests = []

    def hook(core, address, _size, _user):
        if address == 0x7770E:
            requests.append((core.reg_read(UC_ARM_REG_R2),
                             core.reg_read(UC_ARM_REG_R3)))

    uc.hook_add(UC_HOOK_CODE, hook)
    result = call(uc, 0x5116C, (CTX,))
    assert requests == [(0xC0, 0x33)]
    assert result == 0xFFFFFFFF
    assert read_word(uc, CTX + 0x38) == 0
    print("failed negotiation: 0x5116C -> 0xE569C -> GET_PROTOCOL(0xC0,0x33) error")
    print(f"  result={result:#x}, ctx+0x38={read_word(uc, CTX + 0x38)} (no state 1)")


def run_helper(uc: Uc, stop_hook) -> None:
    uc.reg_write(UC_ARM_REG_R1, CTX)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RETURN)
    handle = uc.hook_add(UC_HOOK_CODE, stop_hook)
    try:
        uc.emu_start(0x50C84, RETURN, count=300000)
    finally:
        uc.hook_del(handle)


def state1(uc: Uc) -> None:
    write_words(uc, CTX + 0x5C, 0x2BF9)
    write_words(uc, CTX + 0x60, 0, 0)
    write_words(uc, 0x3FEEC0, RECORD)
    write_words(uc, RECORD, 0)
    write_words(uc, 0xB7CE5C, SCDM)
    write_words(uc, SCDM + 0x5C, 0, 0)
    write_words(uc, SCDM + 0x30, 0)
    attach_calls, aoa_calls, waits = [], [], []
    stopped = []

    def hook(core, address, _size, _user):
        if address in (0x4C2CC, 0xE3CC4):
            attach_calls.append((address, core.reg_read(UC_ARM_REG_R0),
                                 core.reg_read(UC_ARM_REG_R1)))
        elif address == 0xE53B0:
            aoa_calls.append((core.reg_read(UC_ARM_REG_R0),
                              core.reg_read(UC_ARM_REG_R1)))
        elif address == 0x50E0:
            waits.append((core.reg_read(UC_ARM_REG_LR),
                          core.reg_read(UC_ARM_REG_R0),
                          core.reg_read(UC_ARM_REG_R1),
                          core.reg_read(UC_ARM_REG_R2)))
        elif address == 0x50CAC and aoa_calls:
            stopped.append(True)
            core.emu_stop()

    run_helper(uc, hook)
    assert stopped
    assert [c[:2] for c in attach_calls] == [
        (0x4C2CC, 3), (0xE3CC4, 3)
    ]
    assert attach_calls[0][2] == RECORD and attach_calls[1][2] == RECORD
    assert aoa_calls == [(0xB7CE60, 3)]
    assert read_word(uc, CTX + 0x38) == 1
    assert read_word(uc, CTX + 0x60) == 3
    assert read_word(uc, SCDM + 0x30) == 3
    print("state 1: 0x50C84 -> 0x2BF8 -> SCC_attached(3,record) ->")
    print("  SCDM_handle_attach(3,record) -> AOA START boundary(0xB7CE60,3)")


def state4(uc: Uc) -> None:
    write_words(uc, CTX + 0x38, 4)
    write_words(uc, CTX + 0x60, 3)
    calls, waits, wakeups = [], [], []

    def hook(core, address, _size, _user):
        if address in (0x4C2CC, 0xE3CC4, 0x4C538):
            args = (core.reg_read(UC_ARM_REG_R0), core.reg_read(UC_ARM_REG_R1))
            calls.append((address, args, bytes(core.mem_read(CTX + 0x44, 0x2C))))
        elif address == 0x50E0 and core.reg_read(UC_ARM_REG_LR) == 0x50DB0:
            waits.append((
                core.reg_read(UC_ARM_REG_R0),
                core.reg_read(UC_ARM_REG_R1),
                core.reg_read(UC_ARM_REG_R2),
                read_word(core, CTX + 0x60),
                read_word(core, CTX + 0x64),
                bytes(core.mem_read(CTX + 0x44, 0x2C)),
            ))
        elif address == 0x50DB0:
            # Synthetic scheduled completion of the RTOS wait; let detach run,
            # then prevent a second state-4 loop iteration.
            wakeups.append("state-4 wait resumed")
            write_words(core, CTX + 0x38, 0)
        elif address == 0x50CAC and any(c[0] == 0x4C538 for c in calls):
            core.emu_stop()

    run_helper(uc, hook)
    assert [c[0] for c in calls] == [0x4C2CC, 0xE3CC4, 0x4C538]
    assert calls[0][1] == (3, CTX + 0x44)
    assert calls[1][1] == (3, CTX + 0x44)
    assert calls[2][1] == (3, CTX + 0x44)
    assert len(waits) == 1 and waits[0][:3] == (CTX + 0x110, 0xFFFFFFFF, 0)
    assert waits[0][3:5] == (0, 3)
    assert wakeups == ["state-4 wait resumed"]
    attached_record = bytes.fromhex(
        "00000004 00000000 00c10058 00000000 00000000 00b7ce60 "
        "00002bf9 00000003 00000000 00000000 00000000"
    )
    pending_record = bytes.fromhex(
        "00000004 00000000 00c10058 00000000 00000000 00b7ce60 "
        "00002bf9 00000000 00000003 00000000 00000000"
    )
    assert calls[0][2] == attached_record
    assert waits[0][5] == pending_record, waits[0][5].hex()
    assert calls[2][2] == pending_record
    print("state 4: ctx+0x38=4, ctx+0x60=3")
    print(f"  attached={calls[0][1]}, record={attached_record.hex()}")
    print(f"  wait entered at 0x50DAC: args={waits[0][:3]}, ctx+60/64={waits[0][3:5]}")
    print(f"  scheduled wake -> detached={calls[2][1]}, record={pending_record.hex()}")


def start_case(uc: Uc, dac_result: int) -> None:
    arm_return(uc, 0xDAC18, dac_result)
    write_words(uc, 0xB190AC + 0x14, 0)
    write_words(uc, 0xB7CE5C, START_SCDM)
    write_words(uc, START_SCDM, 0, 0, 0, 0, 0, 0, 0, 0)
    write_words(uc, START_SCDM + 0x38, 1)
    write_words(uc, START_SCDM + 0x5C, 1)
    write_words(uc, RECORD + 0x18, 3)
    calls, start_results = [], []

    def hook(core, address, _size, _user):
        if address in (0x4C6C0, 0xE47DC, 0xDAC18):
            calls.append((address, core.reg_read(UC_ARM_REG_R0),
                          core.reg_read(UC_ARM_REG_R1)))
        elif address == 0x27F2:
            start_results.append(core.reg_read(UC_ARM_REG_R0))

    handle = uc.hook_add(UC_HOOK_CODE, hook)
    try:
        for reg, value in (
            (UC_ARM_REG_R0, RECORD), (UC_ARM_REG_R1, 4),
            (UC_ARM_REG_R2, RECORD), (UC_ARM_REG_R3, 0),
            (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, RETURN),
        ):
            uc.reg_write(reg, value)
        uc.emu_start(0x274B, RETURN, count=300000)
    finally:
        uc.hook_del(handle)
    assert [c[0] for c in calls] == [0x4C6C0, 0xE47DC, 0xDAC18]
    assert calls[0][1:] == (3, RECORD)
    assert calls[1][1:] == (3, RECORD)
    assert calls[2][1] == 1 and calls[2][2] == START_SCDM
    assert start_results == [dac_result], (start_results, calls)
    assert read_word(uc, 0xB190AC + 0x14) == 0
    print(
        f"event 4 start: SCC_start(3) -> SCDM_start(3) -> "
        f"0xDAC18={dac_result:#x} -> SCC_start result={start_results[0]:#x}"
    )


def setup_service_message(uc: Uc) -> None:
    write_words(uc, 0xB1EBDC + 0x94, SERVICE_CFG)
    write_words(uc, SERVICE_CFG + 0x44, 0)
    write_words(uc, SERVICE + 4, 0x12345678)
    write_words(uc, SERVICE + 0x0C, 1)
    write_words(uc, SERVICE + 0x88, 0)
    write_words(uc, SERVICE + 0x22C, 1)
    write_words(uc, SERVICE + 0x230, 0)
    write_words(uc, SERVICE + 0x284, PROTOCOL)
    write_words(uc, PROTOCOL + 0x10, CALLBACK)
    write_words(uc, PROTOCOL + 0x14, CALLBACK)
    write_words(uc, PROTOCOL + 0x20, 0x1234)
    write_words(uc, ENVELOPE, PAYLOAD, 12, 12, 0)
    # Service selector 0, framed request (flags 0x0b), BE16 command 3.
    uc.mem_write(PAYLOAD, bytes((0, 0x0B, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0)))
    uc.mem_write(CALLBACK, bytes.fromhex("e3a00000 e12fff1e"))
    write_words(uc, ENGINE + 0x214, 0)


def dispatch_start_request(uc: Uc, timer_handle: int, timer_calls: list) -> None:
    write_words(uc, SERVICE + 0x0C, 1)
    write_words(uc, SERVICE + 0x88, 0)
    arm_return(uc, 0xD7734, ENVELOPE)
    arm_return(uc, 0x15E34C, timer_handle)
    arm_return(uc, 0x15E45C, 0)
    trace = []

    def hook(core, address, _size, _user):
        if address in (0x13F4A8, 0x13F4D4, 0x13BE48, 0x13BF08,
                       0x138A84, 0x14143C, 0x141298, 0x1405F4,
                       0x140824, 0x1407AC, 0x15E34C):
            trace.append((address, tuple(core.reg_read(r) for r in
                          (UC_ARM_REG_R0, UC_ARM_REG_R1,
                           UC_ARM_REG_R2, UC_ARM_REG_R3))))
        if address == 0x15E34C:
            timer_calls.append(tuple(core.reg_read(r) for r in
                                     (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                      UC_ARM_REG_R2, UC_ARM_REG_R3)))
        elif address == 0x13F490:
            write_words(core, SERVICE + 0x88, 1)
        elif address == 0x13F504:
            core.emu_stop()

    handle = uc.hook_add(UC_HOOK_CODE, hook)
    try:
        uc.reg_write(UC_ARM_REG_R4, SERVICE)
        uc.reg_write(UC_ARM_REG_R7, LOCK)
        uc.reg_write(UC_ARM_REG_SP, STACK)
        uc.reg_write(UC_ARM_REG_LR, RETURN)
        uc.emu_start(0x13F4A0, RETURN, count=300000)
    finally:
        uc.hook_del(handle)
    addresses = [c[0] for c in trace]
    for required in (0x13F4D4, 0x13BE48, 0x13BF08, 0x138A84,
                     0x14143C, 0x141298, 0x1405F4, 0x140824,
                     0x1407AC, 0x15E34C):
        assert required in addresses, f"missing service path {required:#x}: {addresses}"
    handler = next(c for c in trace if c[0] == 0x138A84)
    start = next(c for c in trace if c[0] == 0x1407AC)
    assert handler[1][:2] == (SERVICE, ENVELOPE)
    assert start[1][0] == 0, start
    assert timer_calls[-1][:3] == (0x140D84, ENGINE, 0xBB8)
    assert read_word(uc, ENGINE + 0x214) == timer_handle
    print(
        "service command: 0x13F4A8/D7734 -> 0x13F4D4 -> 0x13BE48 "
        "-> 0x138A84(command 3) -> 0x1407AC"
    )
    print(
        f"  queued fields: service={uc.mem_read(PAYLOAD, 1)[0]:#x} "
        f"flags={uc.mem_read(PAYLOAD + 1, 1)[0]:#x} "
        f"command=BE16({uc.mem_read(PAYLOAD + 4, 2).hex()}) "
        f"timer={timer_calls[-1][:3]}, handle={timer_handle:#x}"
    )


def setup_status_pipeline(uc: Uc) -> tuple[list, list]:
    arm_return(uc, 0xD6E28, MSG_HANDLE)
    arm_return(uc, 0x49FB8, 0)
    write_words(uc, MSG_HANDLE, MSG)
    write_words(uc, 0xB1EBCC + 0x174, 1)
    write_words(uc, 0xB1EBCC + 0x188, 0x274B)
    write_words(uc, 0xB1EBCC + 0x1E8, 0)
    write_words(uc, 0xB7CE5C, SCDM_CTX)
    write_words(uc, SCDM_CTX + 0x24, 0)
    write_words(uc, SCDM_CTX + 0x38, TECH_REC)
    uc.mem_write(TECH_REC, bytes(0x40))
    write_words(uc, TECH_REC + 0x10, DATA)
    uc.mem_write(DATA, b"1234567890abcdef1234567890abcdef")
    write_words(uc, ENGINE + 0x220, SCDM_CTX)
    write_words(uc, ENGINE + 0x21C, 0)
    messages, sends = [], []

    def hook(core, address, _size, _user):
        if address == 0x49FB8:
            messages.append(core.reg_read(UC_ARM_REG_R0))
        elif address == 0x2D9E8:
            sends.append(tuple(core.reg_read(r) for r in
                               (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                UC_ARM_REG_R2, UC_ARM_REG_R3)))

    uc.hook_add(UC_HOOK_CODE, hook)
    return messages, sends


def worker(uc: Uc) -> None:
    assert call(uc, 0x4D4BC, (MSG_HANDLE,)) == 0


def run_ready(uc: Uc, messages: list, sends: list) -> None:
    messages.clear()
    uc.mem_write(MSG, bytes(0x60))
    assert call(uc, 0x140D84) == 0
    assert messages == [MSG_HANDLE]
    assert read_word(uc, MSG) == 5
    assert read_word(uc, MSG + 8) == 3
    assert read_word(uc, MSG + 0xC) == 0x200
    assert read_word(uc, ENGINE + 0x21C) == 1
    worker(uc)
    assert read_word(uc, 0xB190AC + 0x14) == 1
    assert sends and sends[-1] == (0x82, 1, 1, 0xF), (
        sends, uc.mem_read(MSG, 0x20).hex(), read_word(uc, 0xB1EBCC + 0x188)
    )


def status_event(uc: Uc, event: int) -> None:
    uc.mem_write(STATUS, bytes(0x100))
    write_words(uc, STATUS + 0x18, 3)
    for reg, value in (
        (UC_ARM_REG_R0, FAKE_CTX), (UC_ARM_REG_R1, event),
        (UC_ARM_REG_R2, STATUS), (UC_ARM_REG_R3, 0),
        (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, RETURN),
    ):
        uc.reg_write(reg, value)
    uc.emu_start(0x274B, RETURN, count=200000)
    assert uc.reg_read(UC_ARM_REG_PC) == RETURN


def lifecycle_cases(uc: Uc) -> None:
    setup_service_message(uc)
    messages, sends = setup_status_pipeline(uc)
    timer_calls, cancels = [], []
    uc.hook_add(
        UC_HOOK_CODE,
        lambda core, address, _size, _user:
        cancels.append(core.reg_read(UC_ARM_REG_R0)) if address == 0x15E45C else None,
        begin=0x15E45C, end=0x15E45C,
    )

    # A removal before the ready timer fires cancels the pending timer and emits no status.
    dispatch_start_request(uc, 0x71000011, timer_calls)
    assert call(uc, 0x14069C) == 0
    assert cancels[-1] == 0x71000011
    assert read_word(uc, ENGINE + 0x214) == 0
    assert messages == []
    print(f"removal before ready: 0x14069C cancels {cancels[-1]:#x}; no 0x200/0x201")

    # The general engine teardown also cancels a pending ready timer.
    dispatch_start_request(uc, 0x71000022, timer_calls)
    assert call(uc, 0x1406D8) == 0
    assert cancels[-1] == 0x71000022, [hex(x) for x in cancels]
    assert read_word(uc, ENGINE + 0x214) == 0
    assert messages == []
    print(f"pending-ready teardown: 0x1406D8 cancels {cancels[-1]:#x}")

    # Reconnect on the same core: a new request schedules, ready is delivered twice.
    # Engine-session reinitialization is an explicit fixture input after teardown.
    write_words(uc, ENGINE + 0x220, SCDM_CTX)
    dispatch_start_request(uc, 0x71000033, timer_calls)
    run_ready(uc, messages, sends)
    run_ready(uc, messages, sends)
    assert sends[-2:] == [(0x82, 1, 1, 0xF)] * 2
    print("duplicate 0x200: real 0x140D84 twice -> two 0x82 app notifications")

    # The local lost producer emits once while ready is set; the next call cancels
    # the still-stored one-shot handle but does not enqueue a second 0x201.
    messages.clear()
    uc.mem_write(MSG, bytes(0x60))
    before = len(sends)
    cancel_count = len(cancels)
    assert call(uc, 0x14069C) == 0
    assert messages == [MSG_HANDLE] and read_word(uc, MSG + 0xC) == 0x201
    assert read_word(uc, ENGINE + 0x21C) == 0
    assert cancels[cancel_count:] == []
    worker(uc)
    assert sends[-1] == (0x203, 1, 0, 0)
    messages.clear()
    cancel_count = len(cancels)
    assert call(uc, 0x14069C) == 0
    assert messages == []
    assert cancels[cancel_count:] == [0x71000033]
    assert len(sends) == before + 1
    print("duplicate 0x201 producer: first emits; second cancels handle without another event")

    # Delivery of a duplicated status is idempotent in state but still sends twice.
    status_event(uc, 0x201)
    status_event(uc, 0x201)
    assert sends[-2:] == [(0x203, 1, 0, 0)] * 2
    assert read_word(uc, 0xB190AC + 0x14) == 0
    print("duplicate 0x201 delivery: real 0x274A twice -> two 0x203 notifications")

    # Full teardown after reconnect/ready forwards lost through stock builder/worker.
    dispatch_start_request(uc, 0x71000044, timer_calls)
    run_ready(uc, messages, sends)
    messages.clear()
    uc.mem_write(MSG, bytes(0x60))
    assert call(uc, 0x1406D8) == 0
    assert messages == [MSG_HANDLE] and read_word(uc, MSG + 0xC) == 0x201, (
        messages, hex(read_word(uc, ENGINE + 0x21C)), uc.mem_read(MSG, 0x20).hex()
    )
    assert read_word(uc, ENGINE + 0x21C) == 0
    worker(uc)
    assert sends[-1] == (0x203, 1, 0, 0)
    assert read_word(uc, ENGINE + 0x21C) == 0
    print("teardown/reconnect: 0x1406D8 -> 0x201/0x203; new command 3 -> ready 0x200")


def main() -> None:
    check_failed_negotiation()
    uc = new_core()
    setup_attach(uc)
    attach_calls = []

    def get_protocol(core, address, _size, _user):
        if address == 0x7770E:
            attach_calls.append((core.reg_read(UC_ARM_REG_R2),
                                 core.reg_read(UC_ARM_REG_R3)))

    uc.hook_add(UC_HOOK_CODE, get_protocol)
    assert call(uc, 0x5116C, (CTX,)) == 0
    assert attach_calls == [(0xC0, 0x33)]
    assert read_word(uc, CTX + 0x34) == 0xB7CE60
    assert read_word(uc, CTX + 0x38) == 1
    state1(uc)
    state4(uc)

    # First start fails at the AA engine-body completion, then succeeds on the same core.
    start_case(uc, 0xFFFFFFF9)
    start_case(uc, 0)
    lifecycle_cases(uc)

    print("PASS: stock v1.27 Gate 2 state, service dispatch, failure, timer, and reconnect cases")


if __name__ == "__main__":
    main()
