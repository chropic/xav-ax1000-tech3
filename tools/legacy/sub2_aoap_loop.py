from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_BIG_ENDIAN
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
)


IMAGE = Path(
    "/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin"
).read_bytes()
MEM_SIZE = 0x1000000
CTX, RECORD, SCDM = 0x800000, 0x810000, 0x820000
STACK, RETURN = 0xF80000, 0xFFF000


def word(uc, address):
    return int.from_bytes(uc.mem_read(address, 4), "big")


def write_words(uc, address, *values):
    uc.mem_write(address, b"".join(v.to_bytes(4, "big") for v in values))


def arm_return(uc, address, value):
    uc.mem_write(
        address,
        bytes.fromhex("e59f0000 e12fff1e") + value.to_bytes(4, "big"),
    )


def thumb_return_zero(uc, address):
    uc.mem_write(address, bytes.fromhex("2000 4770"))


uc = Uc(UC_ARCH_ARM, UC_MODE_BIG_ENDIAN)
uc.mem_map(0, MEM_SIZE)
uc.mem_write(0, IMAGE + bytes(MEM_SIZE - len(IMAGE)))

# Deterministic RTOS/library boundaries; SCC_attached and SCDM_handle_attach
# remain stock code.
thumb_return_zero(uc, 0x50E0)  # event/lock wait
thumb_return_zero(uc, 0x5100)  # event/lock release
for address in (0xD8AF0, 0xD64F4, 0xE0840):
    arm_return(uc, address, 0)
arm_return(uc, 0xE53B0, 0)  # AOAP START accepted

# Singleton transport context and synthetic attached-device record.
write_words(uc, 0xB1EFC8, CTX)
write_words(uc, CTX + 0x34, 0xB7CE60)
write_words(uc, CTX + 0x38, 1)
write_words(uc, CTX + 0x5C, 0x2BF9)  # Thumb callback pointer
write_words(uc, CTX + 0x60, 0)
write_words(uc, CTX + 0x64, 0)
write_words(uc, 0x3FEEC0, RECORD)
write_words(uc, RECORD, 0)
write_words(uc, 0xB7CE5C, SCDM)
write_words(uc, SCDM + 0x5C, 0)
write_words(uc, SCDM + 0x30, 0)

calls = []
aoa_calls = []
wait_calls = []
returned = {}
stopped = False


def hook(core, address, _size, _user):
    global stopped
    if address == 0x50CAC:
        if aoa_calls:
            stopped = True
            core.emu_stop()
    elif address == 0x2BF8:
        calls.append(("tech_callback", address))
    elif address == 0x4C2CC:
        calls.append(("SCC_attached", address, core.reg_read(UC_ARM_REG_R0),
                      core.reg_read(UC_ARM_REG_R1)))
    elif address == 0xE3CC4:
        calls.append(("SCDM_handle_attach", address, core.reg_read(UC_ARM_REG_R0),
                      core.reg_read(UC_ARM_REG_R1)))
    elif address == 0x50E0:
        wait_calls.append((core.reg_read(UC_ARM_REG_R0),
                           core.reg_read(UC_ARM_REG_R1),
                           core.reg_read(UC_ARM_REG_R2)))
    elif address == 0x4C360:
        returned["SCDM_handle_attach"] = core.reg_read(UC_ARM_REG_R0)
        returned["SCC_attached"] = core.reg_read(UC_ARM_REG_R0)
    elif address == 0x2C0E:
        returned["SCC_attached_to_callback"] = core.reg_read(UC_ARM_REG_R0)
    elif address == 0xE53B0:
        aoa_calls.append((core.reg_read(UC_ARM_REG_R0),
                          core.reg_read(UC_ARM_REG_R1)))
    elif address == 0x50CFC:
        returned["AOAP_enable"] = core.reg_read(UC_ARM_REG_R0)


uc.hook_add(UC_HOOK_CODE, hook)
uc.reg_write(UC_ARM_REG_R0, 0)
uc.reg_write(UC_ARM_REG_R1, CTX)
uc.reg_write(UC_ARM_REG_R2, 0)
uc.reg_write(UC_ARM_REG_SP, STACK)
uc.reg_write(UC_ARM_REG_LR, RETURN)
uc.emu_start(0x50C84, RETURN, count=100000)

assert stopped, f"did not stop after one state-1 pass (pc={uc.reg_read(UC_ARM_REG_PC):#x})"
assert calls[:3] == [
    ("tech_callback", 0x2BF8),
    ("SCC_attached", 0x4C2CC, 3, RECORD),
    ("SCDM_handle_attach", 0xE3CC4, 3, RECORD),
]
assert aoa_calls == [(0xB7CE60, 3)]
assert returned["SCDM_handle_attach"] == 0
assert returned["SCC_attached"] == 0
assert returned["SCC_attached_to_callback"] == 0
assert returned["AOAP_enable"] == 0
assert word(uc, CTX + 0x38) == 1
assert word(uc, RECORD) == 4
assert word(uc, SCDM + 0x30) == 3
assert word(uc, SCDM + 0x5C) == RECORD
assert word(uc, CTX + 0x60) == 3
assert word(uc, CTX + 0x64) == 0
assert word(uc, 0xB190AC + 0x14) == 0

print("stock 0x50C84, bounded after one successful state-1 pass")
for call in calls:
    print(
        f"{call[0]} @ {call[1]:#x}"
        + (f" args=({call[2]:#x}, {call[3]:#x})" if len(call) == 4 else "")
    )
print(
    "AOAP enable(handle=%#x, tech=%d) -> %d"
    % (*aoa_calls[0], returned["AOAP_enable"])
)
print(
    "wait args (r0, r1, r2):",
    [tuple(f"{value:#x}" for value in args) for args in wait_calls],
)
print(
    "state: attach_record.flag=%#x SCDM.active_tech=%#x "
    "SCDM.attach_record=%#x ctx+0x34=%#x ctx+0x38=%#x "
    "ctx+0x60=%#x ctx+0x64=%#x AA_ready_flag=%#x"
    % (
        word(uc, RECORD),
        word(uc, SCDM + 0x30),
        word(uc, SCDM + 0x5C),
        word(uc, CTX + 0x34),
        word(uc, CTX + 0x38),
        word(uc, CTX + 0x60),
        word(uc, CTX + 0x64),
        word(uc, 0xB190AC + 0x14),
    )
)
