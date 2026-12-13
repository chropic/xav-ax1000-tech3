"""Bounded v1.27 USB lifecycle checks: manager slot, registry, attach roles.

These fixtures run stock code with synthetic USB state and replace selected
callees (control transfers, logging, the AOAP attach entry, gate helpers). They
are not a boot, USB or phone test.

Usage:
  python3 scripts/trace_usb_lifecycle.py [--main research/decoded/LSO1272/main_16.bin]
"""
from pathlib import Path
import argparse, sys

from unicorn import (Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB,
                     UC_MODE_BIG_ENDIAN, UC_HOOK_CODE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC)

# Stock addresses used below are file offsets == runtime addresses.
RETURN_SENTINEL = 0xBFE000
STACK = 0xBFF000
ARENA = 0xD00000
ARENA_END = 0xDF0000
REGISTRY = 0xB6CAE0
REGISTRY_STATE = 0x40152C      # -5 uninitialised, -4 after 0x76F6E
SLOT = 0xB0FB18                # USB manager bind slot
CTX_GLOBAL = 0xB1EFC8          # AOAP transport singleton
TASK_STATE = 0xB0FBF8          # USB task state, set by 0x7BD6
FAKE_CTX = 0xD10000            # AOAP transport context
DEV = 0xD20000                 # synthetic device descriptor
CFG = 0xD30000                 # synthetic configuration descriptor
IFD = 0xD40000                 # synthetic interface descriptor
PORT = 0xD50000                # synthetic USB port context
CONFIG_BUF = 0xD60000          # raw config descriptor for 0x77072
DEV_BUF = 0xD70000             # descriptor buffers filled by 0x7836A
CFG_BUF = 0xD72000
XFER_MARK = 0xD74000
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

FAIL = 0x80000000


def load_image(path: Path) -> bytearray:
    image = bytearray(path.read_bytes())
    image.extend(b'\0' * (0x1000000 - len(image)))
    return image


def arm_ret(uc: Uc, addr: int, value: int) -> None:
    """ARM: ldr r0,[pc] / bx lr / value, unconditional."""
    uc.mem_write(addr, b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'
                 + value.to_bytes(4, 'big'))


def thumb_zero(uc: Uc, addr: int) -> None:
    """Thumb: movs r0,#0 / bx lr (big-endian), works at any even address."""
    uc.mem_write(addr, b'\x20\x00\x47\x70')


def new_core(image: bytearray) -> Uc:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_BIG_ENDIAN)
    uc.mem_map(0, 0x1000000)
    uc.mem_write(0, bytes(image))
    uc.mem_write(RETURN_SENTINEL, (0xEAFFFFFE).to_bytes(4, 'big'))
    arm_ret(uc, 0xE0840, 0)       # logging
    arm_ret(uc, 0x254324, 0)      # queue reset / logging helper
    for addr in (0x7909C, 0x7E076, 0x790F6, 0x7C02A, 0x7D5C0):
        thumb_zero(uc, addr)      # dispatch gates
    return uc


def read_word(uc: Uc, addr: int) -> int:
    return int.from_bytes(uc.mem_read(addr, 4), 'big')


def write_words(uc: Uc, addr: int, *values: int) -> None:
    uc.mem_write(addr, b''.join(v.to_bytes(4, 'big') for v in values))


def call(uc: Uc, entry: int, *args: int, count: int = 200000) -> int:
    for reg, value in zip(ARGS, args):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    try:
        uc.emu_start(entry, RETURN_SENTINEL, count=count)
    except UcError as exc:
        raise SystemExit(f'entry {entry:#x}: {exc} at '
                         f'{uc.reg_read(UC_ARM_REG_PC):#x}')
    return uc.reg_read(UC_ARM_REG_R0)


def record(uc: Uc, address: int, count: int, calls: list) -> None:
    uc.hook_add(UC_HOOK_CODE, lambda core, *_: calls.append(
        tuple(core.reg_read(reg) for reg in ARGS[:count])),
        begin=address, end=address)


def entries(uc: Uc) -> list[bytes]:
    raw = bytes(uc.mem_read(REGISTRY, 0xA0))
    return [raw[i:i + 16] for i in range(0, 0xA0, 16)]


def aa_entry(uc: Uc) -> int | None:
    for i, entry in enumerate(entries(uc)):
        if entry[:2] == b'\xff\xff' and entry[4:8] == b'\0\x05\x11\x6c':
            return i
    return None


def wipe(uc: Uc) -> None:
    write_words(uc, REGISTRY_STATE, 0xFFFFFFFB)
    assert call(uc, 0x76F6F) == 0
    assert read_word(uc, REGISTRY_STATE) == 0xFFFFFFFC
    write_words(uc, 0xB6CDD8, ARENA, ARENA_END)


def register_stock_drivers(uc: Uc) -> None:
    """The unconditionally reached registrations of host init 0x756A2."""
    assert call(uc, 0x78EE8 | 1) == 0     # hub 9/0
    assert call(uc, 0x7E01A | 1) == 0     # audio 1/0,1/2,1/3 + HID 3/0
    assert call(uc, 0x11F0F0 | 1) == 0    # mass storage 8/6,8/5,8/2,8/4


def prepare_bind(uc: Uc) -> None:
    write_words(uc, CTX_GLOBAL, FAKE_CTX)
    write_words(uc, FAKE_CTX + 0x64, 0)
    write_words(uc, SLOT, 0x51364)
    write_words(uc, TASK_STATE, 1)        # task run state: 0x7B6E returns 0
    write_words(uc, 0x3FEF2C + 0x7C, 0)   # host state 0


def check_host_init_registry(image: bytearray) -> list[str]:
    """Host init leaves nine entries; the CDC driver would fill the last slot."""
    problems = []
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)
    got = entries(uc)
    if sum(e[:2] != b'\0\0' for e in got) != 9:
        problems.append('stock host registrations do not occupy nine slots')
    if call(uc, 0x7BCC4 | 1) != 0:
        problems.append('CDC registration failed')
    if sum(e[:2] != b'\0\0' for e in entries(uc)) != 10:
        problems.append('CDC registration did not fill the tenth slot')
    return problems


def check_config_pointer(image: bytearray) -> list[str]:
    """0x7836A calls 0x77072, which stores interface 0 at port+0x10."""
    problems = []
    uc = new_core(image)
    # 9-byte config header followed by interface 0 (class 6/1/1, no endpoints).
    uc.mem_write(CONFIG_BUF, bytes.fromhex(
        '090220000101008032' '090400000006010100'))
    call(uc, 0x77072 | 1, PORT, CONFIG_BUF, 0, 0)
    if read_word(uc, PORT + 0x10) != CONFIG_BUF + 9:
        problems.append(
            f"config parser stored {read_word(uc, PORT + 0x10):#x} at port+0x10, "
            f'expected {CONFIG_BUF + 9:#x}')
    return problems


DESCRIPTOR = bytes.fromhex(
    '1201000200000040d118e74e000000010001')
CONFIG_DESC = bytes.fromhex(
    '090220000101008032'
    '090400000206010100'
    '07058102400000'
    '07050202400000')


def descriptor_completion(uc: Uc, descriptors: dict) -> list:
    """Emulate the host controller transfer completion at 0x7AC10.

    The transfer struct holds the byte-swapped wValue at +0x36, the buffer
    pointer at +0x10, wLength at +0x3A, actual length at +0x1C and status at
    +0x24. The hook fills the buffer and returns success in r0.
    """
    seen = []

    def hook(core, address, _size, _user):
        transfer = core.reg_read(UC_ARM_REG_R0)
        word = core.mem_read(transfer + 0x36, 2)
        w_value = (word[1] << 8) | word[0]
        length = core.mem_read(transfer + 0x3A, 2)
        w_length = (length[1] << 8) | length[0]
        buffer = int.from_bytes(core.mem_read(transfer + 0x10, 4), 'big')
        data = descriptors.get(w_value, b'')
        count = min(len(data), w_length)
        if count:
            core.mem_write(buffer, data[:count])
        core.mem_write(transfer + 0x1C, count.to_bytes(4, 'big'))
        core.mem_write(transfer + 0x24, (0).to_bytes(4, 'big'))
        seen.append((w_value, count))
        core.reg_write(UC_ARM_REG_R0, 0)
        core.reg_write(UC_ARM_REG_PC, core.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook, begin=0x7AC10, end=0x7AC10)
    return seen


def check_port_to_attach(image: bytearray) -> list[str]:
    """Run 0x789D8 with stock descriptor fetch/parse into 0x77AF4 and bind."""
    problems = []
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)            # nine default entries
    prepare_bind(uc)
    for address in (0x7886, 0x7892, 0x77AB6, 0x7916E):
        thumb_zero(uc, address)           # mode gates, delay
    uc.mem_write(PORT, bytes(0x600))
    write_words(uc, PORT + 8, DEV_BUF, CFG_BUF)
    write_words(uc, PORT + 4, 0)
    uc.mem_write(PORT + 5, b'\x01')       # attached state
    seen = descriptor_completion(uc, {0x0100: DESCRIPTOR, 0x0200: CONFIG_DESC})

    binds, attaches = [], []
    record(uc, 0x513B0, 1, binds)         # usbdiHostBind return
    record(uc, 0x5116C, 1, attaches)      # dispatched attach entry
    if call(uc, 0x789D8 | 1, PORT) != 0:
        problems.append('0x789D8 did not return zero')
    if read_word(uc, PORT + 0x10) != CFG_BUF + 9:
        problems.append('the fetch path did not set port+0x10')
    if binds != [(0,)]:
        problems.append(f'bind result {binds}, expected success')
    if aa_entry(uc) is None:
        problems.append('AA entry was not inserted through the fetch path')
    if attaches != [(PORT,)]:
        problems.append(f'dispatched attach args {attaches}')
    if [value for value, _ in seen[:3]] != [0x0100, 0x0200, 0x0200]:
        problems.append(f'descriptor request order {seen}')
    return problems


def check_bind_path(image: bytearray) -> list[str]:
    """0x779BC reads the manager slot and re-registers FF/FF on attach."""
    problems = []
    # A stale FF/42 entry is cleared before the AA bind.
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)            # nine slots
    prepare_bind(uc)
    assert call(uc, 0x7F374 | 1) == 0     # stale FF/42 entry in slot 9
    bound = []
    record(uc, 0x513B0, 1, bound)         # return of usbdiHostBind in 0x51364
    if call(uc, 0x779BC | 1, FAKE_CTX) != 0:
        problems.append('0x779BC did not return zero')
    if aa_entry(uc) is None:
        problems.append('AA FF/FF entry was not inserted through the slot')
    if bound != [(0,)]:
        problems.append(f'bind return observed as {bound}, expected success')
    if any(e[:2] == b'\xff\x42' for e in entries(uc)):
        problems.append('stale FF/42 entry was not cleared')

    # A stale generic FF/FF entry is also cleared.
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)
    prepare_bind(uc)
    assert call(uc, 0x12ACC | 1) == 0     # stale generic FF/FF entry
    if call(uc, 0x779BC | 1, FAKE_CTX) != 0:
        problems.append('0x779BC with a generic FF/FF entry did not return zero')
    aa = [e for e in entries(uc) if e[:2] == b'\xff\xff']
    if len(aa) != 1 or aa[0][4:8] != b'\0\x05\x11\x6c':
        problems.append('generic FF/FF entry was not replaced by the AA entry')

    # A null manager slot is a no-op, not a crash.
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)
    write_words(uc, CTX_GLOBAL, FAKE_CTX)
    write_words(uc, SLOT, 0)
    write_words(uc, TASK_STATE, 1)
    if call(uc, 0x779BC | 1, FAKE_CTX) != 0:
        problems.append('0x779BC with a null slot did not return zero')
    if aa_entry(uc) is not None:
        problems.append('null slot still inserted an AA entry')

    # A full registry fails silently: 0x779BC still returns zero.
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)
    assert call(uc, 0x7BCC4 | 1) == 0
    prepare_bind(uc)
    bound = []
    record(uc, 0x513B0, 1, bound)
    if call(uc, 0x779BC | 1, FAKE_CTX) != 0:
        problems.append('full-registry bind did not return zero')
    if bound != [(FAIL,)]:
        problems.append(f'full-registry bind return {bound}, expected failure')
    if aa_entry(uc) is not None:
        problems.append('AA entry inserted into a full registry')

    # Null context: the bind still inserts, but the queue reset is aimed at
    # 0x110. A bind change must guard the context to avoid that write.
    uc = new_core(image)
    wipe(uc)
    write_words(uc, CTX_GLOBAL, 0)
    write_words(uc, SLOT, 0x51364)
    resets = []
    record(uc, 0x254324, 2, resets)
    if call(uc, 0x51364) != 0:
        problems.append('0x51364 with a null context returned nonzero')
    if resets != [(0x110, 0)]:
        problems.append(f'null-context queue reset args {resets}')
    if aa_entry(uc) is None:
        problems.append('null-context bind did not insert the AA entry')
    return problems


def attach_context(uc: Uc, n_if: int, cls: int, sub: int, prot: int,
                   apple: bool = False) -> None:
    vid = b'\xac\x05' if apple else b'\x18\xd1'
    uc.mem_write(DEV, bytes(18))
    uc.mem_write(DEV + 8, vid)            # byte order used by 0x77AF4
    uc.mem_write(DEV + 10, b'\x4e\xe7')
    uc.mem_write(CFG, bytes([9, 2, 0x20, 0, n_if, 1, 0, 0x80, 0x32]))
    uc.mem_write(IFD, bytes([9, 4, 0, 0, 2, cls, sub, prot, 0]))
    uc.mem_write(FAKE_CTX + 4, b'\x01')    # configured
    write_words(uc, FAKE_CTX + 8, DEV)
    write_words(uc, FAKE_CTX + 0xC, CFG)
    write_words(uc, FAKE_CTX + 0x10, IFD)
    uc.mem_write(FAKE_CTX + 0x18, bytes(0x88))
    write_words(uc, FAKE_CTX + 0x1C, IFD)
    write_words(uc, TASK_STATE, 1)
    write_words(uc, 0xB0FBE0, 0)
    write_words(uc, 0xB0FBEC, 0)


def check_dispatch_roles(image: bytearray) -> list[str]:
    """0x77AF4 dispatches attach (0x5116C); 0x77D50 dispatches detach (0x51284)."""
    problems = []

    def base() -> Uc:
        uc = new_core(image)
        wipe(uc)
        register_stock_drivers(uc)
        prepare_bind(uc)
        arm_ret(uc, 0xE569C, 1)           # AOAP attach succeeds
        arm_ret(uc, 0xE58EC, 0)           # AOAP detach succeeds
        return uc

    # Phone-like single interface: attach dispatcher reaches AOAP attach.
    uc = base()
    attach_context(uc, 1, 0x06, 0x01, 0x01)
    attach, detach, aoap = [], [], []
    record(uc, 0x5116C, 1, attach)
    record(uc, 0x51284, 1, detach)
    record(uc, 0xE569C, 1, aoap)
    call(uc, 0x77AF4 | 1, FAKE_CTX)
    if not attach:
        problems.append('attach dispatcher did not call 0x5116C')
    if detach:
        problems.append('attach dispatcher called detach 0x51284')
    if not aoap:
        problems.append('0x5116C did not reach 0xE569C for a phone interface')
    if read_word(uc, FAKE_CTX + 0x38) != 1:
        problems.append('0x5116C did not record the AOAP state')

    # Mass storage must not be treated as an AOAP phone.
    uc = base()
    attach_context(uc, 1, 0x08, 0x06, 0x50)
    aoap = []
    record(uc, 0xE569C, 1, aoap)
    call(uc, 0x77AF4 | 1, FAKE_CTX)
    if aoap:
        problems.append('mass-storage interface reached 0xE569C')

    # Apple device: the special non-Apple bind/attach branch is skipped.
    uc = base()
    attach_context(uc, 1, 0x06, 0x01, 0x01, apple=True)
    binds, attach = [], []
    record(uc, 0x51364, 1, binds)
    record(uc, 0x5116C, 1, attach)
    call(uc, 0x77AF4 | 1, FAKE_CTX)
    if binds or attach:
        problems.append('Apple descriptor entered the AA bind/attach branch')

    # Detach dispatcher calls 0x51284, not the attach handler.
    uc = base()
    attach_context(uc, 1, 0x06, 0x01, 0x01)
    assert call(uc, 0x779BC | 1, FAKE_CTX) == 0  # AA entry present
    write_words(uc, FAKE_CTX + 0x34, 0xB7CE60)
    write_words(uc, FAKE_CTX + 0x38, 1)
    attach, detach = [], []
    record(uc, 0x5116C, 1, attach)
    record(uc, 0x51284, 1, detach)
    call(uc, 0x77D50 | 1, FAKE_CTX)
    if not detach:
        problems.append('detach dispatcher did not call 0x51284')
    if attach:
        problems.append('detach dispatcher called attach 0x5116C')
    return problems


def check_reset_lifecycle(image: bytearray) -> list[str]:
    """A host reset wipes the registry but not the manager slot."""
    problems = []
    uc = new_core(image)
    wipe(uc)
    register_stock_drivers(uc)
    prepare_bind(uc)
    assert call(uc, 0x779BC | 1, FAKE_CTX) == 0
    if aa_entry(uc) is None:
        problems.append('AA entry missing before reset')
    assert call(uc, 0x76F6F) == 0          # host reset wipe
    if aa_entry(uc) is not None:
        problems.append('host reset did not wipe the AA entry')
    if read_word(uc, SLOT) != 0x51364:
        problems.append('host reset cleared the manager slot')
    assert call(uc, 0x779BC | 1, FAKE_CTX) == 0
    if aa_entry(uc) is None:
        problems.append('next attach did not restore the AA entry')
    return problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--main', default='research/decoded/LSO1272/main_16.bin')
    args = ap.parse_args()
    image = load_image(Path(args.main))

    problems = []
    problems += check_host_init_registry(image)
    problems += check_config_pointer(image)
    problems += check_port_to_attach(image)
    problems += check_bind_path(image)
    problems += check_dispatch_roles(image)
    problems += check_reset_lifecycle(image)

    if problems:
        print('FAIL:')
        for p in problems:
            print('  ' + p)
        sys.exit(1)

    print(f'OK: stock v1.27 ({args.main}) USB lifecycle')
    print('  host init: 9 entries (hub, audio x3, HID, mass storage x4);')
    print('  CDC would occupy the tenth slot')
    print('  manager slot: >=1 read at 0x779CC, three writes, clear path 0x2A8C4')
    print('  config path: 0x77072 stores interface 0 at port+0x10')
    print('  port fetch: 0x789D8 -> 0x7836A/0x77072 -> 0x77AF4 -> bind ->')
    print('  0x5116C dispatch (stock descriptor requests, synthetic completions)')
    print('  attach: 0x779BC -> 0x51364 -> usbdiHostBind(FF/FF, AA callbacks)')
    print('  rebind clears stale FF/42 and FF/FF first; full registry fails')
    print('  silently and 0x779BC still returns zero')
    print('  attach dispatch 0x77AF4 -> 0x5116C -> 0xE569C; detach')
    print('  dispatch 0x77D50 -> 0x51284; mass storage and Apple skipped')
    print('  host reset wipes the registry, leaves the slot, next attach rebinds')


if __name__ == '__main__':
    main()
