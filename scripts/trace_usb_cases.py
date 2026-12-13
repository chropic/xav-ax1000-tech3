"""Gate 1 USB port/init edge cases for stock LSO1272 v1.27.

Usage: python3 scripts/trace_usb_cases.py
"""
from pathlib import Path
import sys

from unicorn import UC_HOOK_CODE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import trace_usb_lifecycle as L


MMIO = (0x3DA00000, 0x3A800000)
INIT_STUBS = (0x79150, 0x6EE78, 0x6EEDA, 0x6EEE6, 0x6EE88,
              0x52A92, 0x762D0)
FETCH_GATES = (0x7886, 0x7892, 0x77AB6, 0x7916E)
EXPECTED_FETCH = [(0x0100, 18), (0x0200, 9), (0x0200, 32),
                  (0x0300, 0), (0x0301, 0), (0x0001, 0)]
EXPECTED_DEFAULT = [
    (b'\x09\x00', 0x78CF1),
    (b'\x01\x01', 0x7DD81), (b'\x01\x02', 0x7DD81),
    (b'\x01\x03', 0x7DD81), (b'\x03\x00', 0x7DD81),
    (b'\x08\x06', 0x11EF91), (b'\x08\x05', 0x11EF91),
    (b'\x08\x02', 0x11EF91), (b'\x08\x04', 0x11EF91),
]
FAIL = 0x80000000
PORT_ERROR = 0xFFFFFFFF


def new_host(image: bytearray, cdc: int = 0):
    uc = L.new_core(image)
    for base in MMIO:
        uc.mem_map(base, 0x10000)
    for addr in INIT_STUBS:
        L.thumb_zero(uc, addr)

    # Fixture input only: call the property setter directly; this does not
    # establish who dispatches property 0x7331 during boot.
    L.call(uc, 0x7881, cdc)
    L.write_words(uc, 0x401528, 1)  # host audio/HID registration enabled
    L.write_words(uc, 0xB0FB80, 0)
    L.write_words(uc, 0x40152C, 0xFFFFFFFB)

    def seed_allocator(core, address, _size, _user):
        if address == 0x756E8:
            L.write_words(core, 0xB6CDD8, L.ARENA, L.ARENA_END)

    uc.hook_add(UC_HOOK_CODE, seed_allocator)
    return uc


def init_host(uc) -> int:
    return L.call(uc, 0x756A3, count=1_000_000)


def registration_rows(uc):
    return [(e[:2], int.from_bytes(e[4:8], 'big'))
            for e in L.entries(uc) if e[:2] != b'\0\0']


def hex_calls(calls):
    return [tuple(f'{value:#x}' for value in args) for args in calls]


def hex_requests(seen):
    return [(f'{value:#06x}', size) for value, size in seen]


def assert_host_registry(uc, cdc: int):
    expected = EXPECTED_DEFAULT.copy()
    if cdc:
        expected.insert(5, (b'\x02\x0d', 0x7BBE9))
    assert registration_rows(uc) == expected, registration_rows(uc)
    assert L.read_word(uc, 0x40152C) == 0xFFFFFFFC


def init_hit(uc):
    hits = []
    uc.hook_add(UC_HOOK_CODE, lambda *_: hits.append(1),
                begin=0x756A2, end=0x756A2)
    return hits


def port_case(image, cdc: int, descriptors: dict, repeats: int = 1):
    uc = new_host(image, cdc)
    assert init_host(uc) == 0
    assert_host_registry(uc, cdc)
    L.prepare_bind(uc)
    for address in FETCH_GATES:
        L.thumb_zero(uc, address)

    uc.mem_write(L.PORT, bytes(0x600))
    L.write_words(uc, L.PORT + 8, L.DEV_BUF, L.CFG_BUF)
    L.write_words(uc, L.PORT + 4, 0)
    uc.mem_write(L.PORT + 5, b'\x01')
    seen = L.descriptor_completion(uc, descriptors)
    binds, attaches = [], []
    L.record(uc, 0x513B0, 1, binds)
    L.record(uc, 0x5116C, 1, attaches)
    results = [L.call(uc, 0x789D9, L.PORT, count=500_000)
               for _ in range(repeats)]
    return uc, results, seen, binds, attaches


def test_init(image):
    for cdc, count in ((0, 9), (1, 10)):
        uc = new_host(image, cdc)
        assert init_host(uc) == 0
        assert_host_registry(uc, cdc)
        print(f'host init: CDC={cdc}, entries={count}, '
              f'state={L.read_word(uc, 0x40152C):#010x}')


def test_port_edges(image):
    uc, results, seen, binds, attaches = port_case(image, 0, {})
    assert results == [PORT_ERROR] and seen == [(0x0100, 0), (0x0200, 0),
                                                (0x0200, 0)]
    assert L.read_word(uc, L.PORT + 0x10) == 0 and not binds and not attaches
    print(f'descriptor failure: ret={[hex(x) for x in results]}, '
          f'requests={hex_requests(seen)}, '
          f'port+0x10={L.read_word(uc, L.PORT + 0x10):#x}, '
          f'bind/attach={hex_calls(binds)}/{hex_calls(attaches)}')

    header_only = {0x0100: L.DESCRIPTOR,
                   0x0200: bytes.fromhex('090209000101008032')}
    uc, results, seen, binds, attaches = port_case(image, 0, header_only)
    assert results == [PORT_ERROR] and seen == [(0x0100, 18), (0x0200, 9),
                                                (0x0200, 9)]
    assert L.read_word(uc, L.PORT + 0x10) == 0 and not binds and not attaches
    print(f'no interface 0/alt 0: ret={[hex(x) for x in results]}, '
          f'requests={hex_requests(seen)}, '
          f'port+0x10={L.read_word(uc, L.PORT + 0x10):#x}, '
          f'bind/attach={hex_calls(binds)}/{hex_calls(attaches)}')

    # A short device descriptor fails the fetch but can leave port+0x10 set by
    # the parser; the fetch result, not port+0x10, gates the attach.
    for size in (8, 17):
        uc, results, seen, binds, attaches = port_case(
            image, 0, {0x0100: L.DESCRIPTOR[:size], 0x0200: L.CONFIG_DESC})
        assert results == [PORT_ERROR], (size, results)
        assert not binds and not attaches and L.aa_entry(uc) is None
        assert L.read_word(uc, L.PORT + 0x10) != 0
        print(f'short device descriptor ({size}B): ret=-1, no attach, '
              f'port+0x10={L.read_word(uc, L.PORT + 0x10):#x}')

    uc, results, seen, binds, attaches = port_case(
        image, 0, {0x0100: L.DESCRIPTOR, 0x0200: L.CONFIG_DESC}, repeats=2)
    assert results == [0, 0]
    assert seen == EXPECTED_FETCH * 2
    assert binds == [(0,), (0,)] and attaches == [(L.PORT,), (L.PORT,)]
    assert L.read_word(uc, L.PORT + 0x10) == L.CFG_BUF + 9
    assert L.aa_entry(uc) == 9
    assert sum(e[:2] != b'\0\0' for e in L.entries(uc)) == 10
    assert sum(e[:2] == b'\xff\xff' for e in L.entries(uc)) == 1
    print(f'phone-like fetch x2: ret={[hex(x) for x in results]}, '
          f'requests={hex_requests(seen)}, '
          f'port+0x10={L.read_word(uc, L.PORT + 0x10):#x}, '
          f'bind={hex_calls(binds)}, 0x5116c={hex_calls(attaches)}, '
          f'AA slot={L.aa_entry(uc)}, '
          f'occupied=10')

    uc, results, seen, binds, attaches = port_case(
        image, 1, {0x0100: L.DESCRIPTOR, 0x0200: L.CONFIG_DESC})
    assert results == [0] and seen == EXPECTED_FETCH
    assert binds == [(FAIL,)] and not attaches and L.aa_entry(uc) is None
    assert sum(e[:2] != b'\0\0' for e in L.entries(uc)) == 10
    print(f'CDC-full fetch: ret={[hex(x) for x in results]}, '
          f'bind={hex_calls(binds)}, 0x5116c={hex_calls(attaches)}, '
          f'AA slot={L.aa_entry(uc)}, occupied=10')


def test_reset_irq(image):
    uc = new_host(image)
    assert init_host(uc) == 0
    L.prepare_bind(uc)
    assert L.call(uc, 0x779BD, L.FAKE_CTX) == 0
    assert L.aa_entry(uc) == 9
    L.write_words(uc, 0xB6B378, 1)
    L.write_words(uc, 0x3A800014, 1)
    hits = init_hit(uc)
    assert L.call(uc, 0x7581F, count=1_000_000) == 0
    assert hits == [1] and L.aa_entry(uc) is None
    assert L.read_word(uc, L.SLOT) == 0x51364
    assert sum(e[:2] != b'\0\0' for e in L.entries(uc)) == 9
    bind = []
    L.record(uc, 0x513B0, 1, bind)
    assert L.call(uc, 0x779BD, L.FAKE_CTX) == 0
    assert bind == [(0,)] and L.aa_entry(uc) == 9
    assert sum(e[:2] != b'\0\0' for e in L.entries(uc)) == 10
    print('reset 0x7581e: init hits=1, registry=9, AA cleared, '
          'slot=0x51364 retained; next attach rebinds once')

    for cdc in (0, 1):
        uc = new_host(image, cdc)
        L.write_words(uc, 0xB6B368, 8)
        L.write_words(uc, 0x3A800000, 0, 0)
        L.write_words(uc, 0x3A800014, 0x10000000)
        hits = init_hit(uc)
        assert L.call(uc, 0x75739, count=1_000_000) == 0
        assert hits == [1]
        assert_host_registry(uc, cdc)
        print(f'IRQ 0x75738 state=8: CDC={cdc}, init hits=1, '
              f'entries={len(registration_rows(uc))}')


def test_late_context(image):
    uc = new_host(image)
    assert init_host(uc) == 0
    L.prepare_bind(uc)
    L.write_words(uc, L.CTX_GLOBAL, 0)
    resets, bind = [], []
    L.record(uc, 0x254324, 2, resets)
    L.record(uc, 0x513B0, 1, bind)
    assert L.call(uc, 0x51364) == 0
    assert resets == [(0x110, 0)] and bind == [(0,)]
    assert L.aa_entry(uc) == 9

    L.write_words(uc, 0xB6B378, 1)
    L.write_words(uc, 0x3A800014, 1)
    assert L.call(uc, 0x7581F, count=1_000_000) == 0
    assert L.aa_entry(uc) is None

    L.write_words(uc, L.CTX_GLOBAL, L.FAKE_CTX)
    L.write_words(uc, L.FAKE_CTX + 0x64, 1)
    resets, bind = [], []
    L.record(uc, 0x254324, 2, resets)
    L.record(uc, 0x513B0, 1, bind)
    assert L.call(uc, 0x51364) == 0
    assert resets == [(L.FAKE_CTX + 0x110, 0)] and bind == [(0,)], (
        resets, bind)
    assert L.aa_entry(uc) == 9
    print(f'null then late context: reset args={hex_calls(resets)}, '
          f'bind={hex_calls(bind)}, '
          f'AA slot={L.aa_entry(uc)}; null-context reset target is 0x110')


def test_non_aa_controls(image):
    for kind in ('mass-storage', 'Apple/CarPlay USB'):
        uc = new_host(image)
        assert init_host(uc) == 0
        L.prepare_bind(uc)
        L.arm_ret(uc, 0xE569C, 1)
        if kind == 'mass-storage':
            L.attach_context(uc, 1, 0x08, 0x06, 0x50)
        else:
            L.attach_context(uc, 1, 0x06, 0x01, 0x01, apple=True)
        calls = {address: [] for address in
                 (0x513B0, 0x5116C, 0x11EF90, 0xE569C, 0x779BC)}
        for address, hits in calls.items():
            L.record(uc, address, 1, hits)
        result = L.call(uc, 0x77AF5, L.FAKE_CTX)
        assert calls[0xE569C] == []
        if kind == 'mass-storage':
            assert calls[0x513B0] == [(0,)] and calls[0x11EF90]
        else:
            assert calls[0x513B0] == [] and calls[0x779BC] == []
            assert calls[0x5116C] == []
        print(f'{kind} control: ret={result:#x}, '
              f'bind={hex_calls(calls[0x513B0])}, '
              f'0x5116c={len(calls[0x5116C])}, '
              f'mass callback={len(calls[0x11EF90])}, '
              f'0xE569C={len(calls[0xE569C])}')


def test_property_bytes(image):
    setter_rows = (0x7C4B58, 0x7F1C9E, 0x804BEC)
    expected = bytes.fromhex('7881000173310000')
    assert image[0x7880:0x7886] == bytes.fromhex('496762c84770')
    assert int.from_bytes(image[0x7A20:0x7A24], 'big') == 0xB0FB60
    assert all(image[address:address + 8] == expected
               for address in setter_rows)
    print('property bytes: 0x7331 -> Thumb 0x7881 at '
          '0x7c4b58/0x7f1c9e/0x804bec; setter stores at 0xb0fb8c')


def main():
    image = L.load_image(ROOT / 'research/decoded/LSO1272/main_16.bin')
    test_property_bytes(image)
    test_init(image)
    test_port_edges(image)
    test_reset_irq(image)
    test_late_context(image)
    test_non_aa_controls(image)
    print('OK: Gate 1 stock port/init edge cases (synthetic boundaries only)')


if __name__ == '__main__':
    main()
