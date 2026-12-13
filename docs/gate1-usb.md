# Gate 1 — USB port/init cases (stock LSO1272 v1.27)

## Outcome

No firmware change is justified. The stock fetch/parse/rebind path succeeds
twice with one AA registry entry when the CDC registration is off. When CDC is
enabled, stock host init fills all ten entries and the AA bind fails with
`0x80000000`; the top-level port fetch still returns zero and no AA attach
callback is dispatched. This is a demonstrated failure mechanism, **not proof
that the reported unit had CDC enabled or that registry capacity caused its
missing source**.

Reproduce the new cases with:

```sh
python3 scripts/trace_usb_cases.py
```

## Baseline fixtures

Image SHA-256 matches the required stock image:
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`
(11,592,320 bytes).

All twelve required fixtures pass; `./scripts/run_fixtures.sh` checks the image
hash first. The table records the results relevant to this gate.

| Command | Exact result relevant to this gate |
|---|---|
| `scripts/check_aa_stack.py` | `OK`; stock maps tech 3 to Android Auto, `0x51364` to FF/FF AOAP callbacks, and AA start to `SCC_start(3) -> SCDM_start(3) -> 0xDAC18`. |
| `scripts/trace_usb_lifecycle.py` | `OK`; nine default registrations; `0x77072` sets `port+0x10`; successful `0x789D8 -> 0x7836A -> 0x77AF4 -> bind -> 0x5116C`; reset clears registry but retains slot and next attach rebinds. |
| `scripts/trace_aa_session.py` | `OK`; attach/Get Protocol, state 1, tech-3 attach, start, and locally produced ready/lost delivery all run in the bounded fixture. Phone negotiation, descriptor traffic, and projection remain boundaries. |
| `scripts/trace_aa_state.py` | `PASS`; failed GET_PROTOCOL leaves state 0; state-1/state-4 transitions and service command 3 reach `0x1407AC`; removal/pending-ready cancellation, duplicate events, and a local teardown/reconnect sequence are covered. |
| `scripts/trace_stock_aa.py` | `OK`; CarPlay tech-2 start success sets `+0x70=1`, failure leaves it 0; tech-3 start does not set that flag in the tested pending case; AA ready/lost toggles `+0x14` and sends `0x82`/`0x203`; UI cases reach the mocked resource handler. |

These are local stock-code fixtures, not phone or hardware validation.

## New fixture results

### Host init and registry

The fixture runs stock `0x756A2`, rather than manually registering its drivers.
It ends in registry state `0xFFFFFFFC`.

| Input to CDC property | Occupied registration slots |
|---|---|
| `0` | 9: `09/00 -> 0x78CF1`; `01/01`, `01/02`, `01/03`, `03/00 -> 0x7DD81`; `08/06`, `08/05`, `08/02`, `08/04 -> 0x11EF91` |
| `1` | The same entries plus `02/0D -> 0x7BBE9`, filling slot 10 |

The direct setter call used to seed the CDC property is a fixture input, not
evidence of how boot sets it.

### Port fetch, errors, repeat, and capacity

The device descriptor is
`1201000200000040d118e74e000000010001`. The successful configuration is
`0902200001010080320904000002060101000705810240000007050202400000`
(interface `06/01/01`). Results:

| Case | Exact observations |
|---|---|
| Empty descriptor data | `0x789D8 = 0xFFFFFFFF`; requests `(0x0100,0)`, `(0x0200,0)`, `(0x0200,0)`; `port+0x10=0`; no bind or `0x5116C`. The completion hook reports successful controller status with zero actual bytes; it does not inject a hardware error status. |
| Header only, no interface 0/alternate 0 | `0x789D8 = 0xFFFFFFFF`; requests `(0x0100,18)`, `(0x0200,9)`, `(0x0200,9)`; `port+0x10=0`; no bind or `0x5116C`. |
| Short device descriptor (8 or 17 bytes) | `0x789D8 = 0xFFFFFFFF`; no bind or `0x5116C`; the parser still leaves `port+0x10=0xD72009`, so the fetch result, not `port+0x10`, gates the attach. |
| Successful phone-like fetch, repeated twice on the same port | Each pass requests `(0x0100,18)`, `(0x0200,9)`, `(0x0200,32)`, `(0x0300,0)`, `(0x0301,0)`, `(0x0001,0)`. Both calls return `0`; `port+0x10=0xD72009`; bind results are `[0,0]`; `0x5116C` receives `0xD50000` twice; AA remains at slot 9 with exactly one FF/FF entry; total occupied entries remain 10. |
| CDC enabled/full table, successful descriptor fetch | `0x789D8 = 0`; bind result is `0x80000000`; `0x5116C` is not called; AA entry is absent; ten entries remain occupied. The failure is hidden by the attach path’s zero return. |

Thus descriptor acquisition and interface-pointer setup are not the first
failure in these synthetic cases. The full-table case isolates a later bind
failure, conditional on the CDC guard being 1.

### Reset, IRQ init, and late context

- **Reset:** after a successful AA bind, call stock reset entry `0x7581E` with
  `0xB6B378=1` and `0x3A800014=1`. It reaches `0x756A2` once, leaves nine
  registrations, removes the AA entry, and retains manager slot
  `[0xB0FB18]=0x51364`. The next `0x779BC` call binds successfully and restores
  one AA entry at slot 9.
- **IRQ:** call `0x75738` with state `[0xB6B368]=8`, MMIO
  `[0x3A800000]=0`, `[0x3A800004]=0`, `[0x3A800014]=0x10000000`. It reaches
  `0x756A2` once and leaves 9 entries with CDC 0 or 10 with CDC 1.
- **Null then late transport context:** with `[0xB1EFC8]=0`, direct stock bind
  `0x51364` returns 0, inserts AA at slot 9, and calls the reset boundary with
  `(0x110,0)`. After reset clears that entry, setting the singleton to synthetic
  context `0xD10000` and `ctx+0x64=1` lets the next `0x51364` return 0, call
  reset with `(0xD10110,0)`, and insert one AA entry. This demonstrates local
  late-context behavior only; it does not establish when the real singleton is
  created during boot.
- The existing lifecycle fixture also verifies a null manager slot
  `[0xB0FB18]=0`: `0x779BC` returns 0 without inserting AA.

### Non-AA controls

- **Mass storage (`08/06/50`):** `0x77AF4` returns `0x80000000`; bind succeeds;
  `0x5116C` is reached once but rejects the interface before `0xE569C`; the
  stock mass-storage callback at `0x11EF90` is reached twice.
- **Apple/CarPlay USB (`VID AC05`, `06/01/01`):** `0x77AF4` returns
  `0x80000000`; no bind, `0x5116C`, mass-storage callback, or `0xE569C` occurs.
- The separate stock CarPlay control in `trace_stock_aa.py` still reports
  tech-2 start success as `+0x70=1` and failure as `+0x70=0`.

## Property `0x7331` and the boot-order gap

Stock bytes establish the key-to-setter mapping and the setter’s storage:

- `0x7880`: `49 67 62 C8 47 70` — load literal `0xB0FB60`, store `r0` at
  `[r1+0x2C]`, return. This writes `0xB0FB8C`.
- The literal at `0x7A20` is `00 B0 FB 60` (`0xB0FB60`).
- The complete row `78 81 00 01 73 31 00 00` occurs at `0x7C4B58`,
  `0x7F1C9E`, and `0x804BEC`: Thumb pointer `0x7881`, type 1, key `0x7331`.
  The preceding type-2 row is key `0x732F`; its handler field varies across
  the copies (`0xF436`, `0xC57C`, `0xF4CA`). The old byte check crossed the
  boundary between those two records.
- `python3 tools/callers.py 0x7880` reports **0 direct call sites**.
- At `0x75700`, stock calls getter `0x7886`, compares its result to 1, and
  calls CDC registration `0x7BCC4` at `0x75708` only on equality.

The row has no value field: it is a definition (handler, type, key), not a
stored setting. A search for an in-image default key/value pair for `0x7331`
found none, and the setter has no direct caller. The property value therefore
comes from the runtime settings/property dispatcher, not from this image, so
the production CDC state cannot be derived offline from `main_16.bin`. Both
CDC states remain fixture inputs.

The indirect property-table dispatcher and its boot-time caller were not
resolved. Therefore this evidence does **not** establish whether boot invokes
setter `0x7880` before host init reads the property at `0x75700`; the actual
CDC guard value and registry occupancy on the reported unit remain unknown.

## Fixture boundaries and remaining unknowns

The firmware is stock and linked at address 0 in the big-endian ARM/Thumb
Unicorn fixture. The new fixture maps MMIO at `0x3DA00000` and `0x3A800000`,
seeds synthetic MMIO/IRQ/reset values, and sets the allocator arena
`0xD00000–0xDF0000` at `0x756E8`. It replaces selected return-zero helpers
(`0x79150`, `0x6EE78`, `0x6EEDA`, `0x6EEE6`, `0x6EE88`, `0x52A92`, `0x762D0`);
the shared helper also stubs logging/reset and dispatch gates. Port fetch cases
additionally bypass mode/delay gates at `0x7886`, `0x7892`, `0x77AB6`, and
`0x7916E`. The host-controller completion hook at `0x7AC10` copies requested
descriptor bytes and supplies actual length/status.
The shared core also stubs logging `0xE0840`, queue reset `0x254324`, and
dispatch gates `0x7909C`, `0x7E076`, `0x790F6`, `0x7C02A`, `0x7D5C0`.
Non-AA controls replace `0xE569C` with a return-one sentinel and record calls;
no invocation was observed. Controls use synthetic context `0xD10000`, port
`0xD50000`, and descriptor buffers `0xD70000`/`0xD72000`.

`trace_wired_cases.py` covers three wired edges: a normal-mode product id
(`0x4EE7`) after the technology latch is 3 stays at state 1 instead of state
4; detach followed by a retry re-binds and returns to state 1 with one AA
entry; and a failed GET_PROTOCOL reply leaves state 0 with the AA entry still
bound. All use the real 0x789D8/0x5116C path.

The `port+4` input used by the wired fixture was traced: it is an
interface/endpoint index, not the configuration value. The enumeration path
`0x78A90` allocates the port, finds a free index, stores it at `port+4`, and
calls `0x789D8`; `0x789D8` then takes the `0x78850` configured-port path rather
than the first-enumeration fetch. `0x78A90` has no direct caller (indirect
dispatch), so the host event that invokes it and the real attach dispatch for
a configured interface are not yet joined. The wired fixture therefore supplies
`port+4` directly and documents it.

Still unknown: whether CDC is enabled in production; whether the reported phone
returns valid descriptors and completes AOA negotiation; whether accessory
re-enumeration, wired service start, source visibility/selection, presentation,
and teardown/reconnect reach their stock paths. Hardware error-status and
reordered-descriptor cases are not covered. No USB traffic,
device interaction, flashing, or real-phone behavior was tested.
