"""Bounded stock resource-queue handoff for Sony XAV-AX1000 v1.27.

Only queue send/receive, worker mutex/task exit, message, callback target, and
message release are synthetic. Stock dispatch code runs through the callback
call site. This does not exercise the resource producer or any window.

Run with: python3 .scratch/gate4_presentation_cases.py
"""
from hashlib import sha256
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB
from unicorn import UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
)


IMAGE = Path("research/decoded/LSO1272/main_16.bin")
IMAGE_SHA256 = "c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0"
RETURN, STACK = 0xFFF000, 0xF80000
CTX, QUEUE, MESSAGE, PACKET = 0xC10000, 0x71000001, 0xC20000, 0xC21000
CALLBACK_OBJECT, CALLBACK, CALLBACK_DATA = 0xC30000, 0xC31000, 0xC32000


def write_words(uc: Uc, address: int, *values: int) -> None:
    uc.mem_write(address, b"".join(v.to_bytes(4, "big") for v in values))


def arm_return(uc: Uc, address: int, value: int) -> None:
    uc.mem_write(
        address,
        bytes.fromhex("e59f0000 e12fff1e") + value.to_bytes(4, "big"),
    )


def thumb_zero(uc: Uc, address: int) -> None:
    uc.mem_write(address, bytes.fromhex("2000 4770"))


def run_case() -> None:
    image = IMAGE.read_bytes()
    assert sha256(image).hexdigest() == IMAGE_SHA256, f"unexpected firmware image: {IMAGE}"
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0, 0x1000000)
    uc.mem_write(0, image + bytes(0x1000000 - len(image)))
    uc.mem_write(RETURN, (0xEAFFFFFE).to_bytes(4, "big"))
    thumb_zero(uc, 0x50E0)  # worker mutex acquire
    thumb_zero(uc, 0x5100)  # worker mutex release
    thumb_zero(uc, 0x520E)  # RTOS task-exit boundary
    arm_return(uc, CALLBACK, 1)

    # Engine context and callback fields are fixture inputs, not boot evidence.
    write_words(uc, CTX + 8, QUEUE)
    write_words(uc, CTX + 0x5C, 1)
    write_words(uc, CTX + 0x60, 0xC33000)
    write_words(uc, CTX + 0x220, 0)
    write_words(uc, CTX + 0x22C, 1)
    write_words(uc, CTX + 0x278, CALLBACK_OBJECT)
    write_words(uc, CTX + 0x27C, CALLBACK_DATA)
    write_words(uc, CTX + 0x288, 0)
    write_words(uc, CALLBACK_OBJECT + 4, CALLBACK)
    write_words(uc, MESSAGE, PACKET, 8)
    packet = bytearray(8)
    packet[0] = 0x80
    packet[1] = 0  # bounded non-fragmented callback-dispatch branch
    uc.mem_write(PACKET, bytes(packet))

    fifo: list[int] = []
    sends, receives, callbacks, releases = [], [], [], []

    def hooks(core, address, _size, _user):
        if address == 0xD75FC:  # synthetic RTOS queue-send boundary
            args = tuple(core.reg_read(reg) for reg in
                         (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            sends.append(args)
            fifo.append(args[1])
            core.reg_write(UC_ARM_REG_R0, 1)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))
        elif address == 0xD7734:  # synthetic receive/scheduling boundary
            queue_handle = core.reg_read(UC_ARM_REG_R0)
            timeout = core.reg_read(UC_ARM_REG_R1)
            receives.append((queue_handle, timeout))
            if fifo:
                result = fifo.pop(0)
            else:
                if len(receives) == 2:
                    write_words(core, CTX + 0x5C, 0)
                    write_words(core, CTX + 0x22C, 0)
                result = 0
            core.reg_write(UC_ARM_REG_R0, result)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))
        elif address == CALLBACK:
            callbacks.append(tuple(core.reg_read(reg) for reg in
                                   (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)))
        elif address == 0x13E444:  # message release boundary
            releases.append((core.reg_read(UC_ARM_REG_R0),
                             core.reg_read(UC_ARM_REG_R1)))
            core.reg_write(UC_ARM_REG_R0, 0)
            core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hooks)

    def call(entry: int, args: tuple[int, ...]) -> int:
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            uc.reg_write(reg, value)
        uc.reg_write(UC_ARM_REG_SP, STACK)
        uc.reg_write(UC_ARM_REG_LR, RETURN)
        uc.emu_start(entry, RETURN, count=300_000)
        assert uc.reg_read(UC_ARM_REG_PC) == RETURN, f"{entry:#x} did not return"
        return uc.reg_read(UC_ARM_REG_R0)

    assert call(0x13F5E8, (CTX, MESSAGE)) == 1
    assert fifo == [MESSAGE]
    assert call(0x140C28, (0, CTX)) == 0
    assert sends == [(QUEUE, MESSAGE, 1000)]
    assert receives == [(QUEUE, 1000), (QUEUE, 1000), (QUEUE, 1)]
    assert callbacks == [(CALLBACK_DATA, PACKET, 8)]
    assert releases == [(CTX, MESSAGE)]
    assert fifo == []
    print("resource queue: 0x13F5E8 -> D75FC(ctx+8) -> "
          "0x140C28/D7734 -> 0x13F71C -> 0x13F548 callback")
    print("  synthetic queue, scheduling, payload, callback and release; "
          "no resource producer or window path")


if __name__ == "__main__":
    run_case()
    print("PASS: bounded stock Gate 4 resource-queue handoff")
