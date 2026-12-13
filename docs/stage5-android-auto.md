# Stage 5: the Android Auto path in v1.27

**Historical map.** This was the initial transport/session pass. Later stock
traces superseded parts of it; use [status.md](status.md) and
[stock-trace.md](stock-trace.md) for current evidence.

Goal: find what stands between the XAV-AX1000 as shipped (CarPlay only) and a
working Android Auto session, using only the supplied v1.27 image.

Scope: v1.27 (`LSO1272.FIR`, header version `0x1272`) only. v1.25 is excluded
(offsets unverified) and v2.00 is excluded (SHA-256 + RSA verification), as
agreed. This stage changes nothing and touches no hardware.

Every address is a file offset in `research/decoded/LSO1272/main_16.bin` and,
because the image is linked at 0, also a runtime address.
`scripts/check_aa_stack.py` checks selected instruction bytes, strings, and
branch targets. It is a spot check, not an image identity or reachability test.

## Result in one paragraph

The v1.27 image contains Android Auto transport and session-start code. A
callback reports Android Auto (tech 3) if invoked. The evidence does not establish
normal USB registration, successful negotiation, or a selectable source.
The reported stock unit shows no Android Auto entry with a capable phone.

## The tech enum

The connectivities are numbered in one table at `0xD6500`:

| id | name | meaning |
|---|---|---|
| 0 | `None` | nothing attached |
| 1 | `iAP` | iPod accessory protocol |
| 2 | `CarPlay` | CarPlay |
| 3 | `AndroidAuto` | Android Auto |
| 4 | `CarLife` | Baidu CarLife |
| 5 | `unknown` | invalid |

Android Auto is technology **3** in these paths. Callback event values are a
separate field.

## The start path

```
SCC_LibStatusCB (0x274A)
  technology [r5+0x18] == 3 and event r4 == 4
  -> blx SCC_start(tech=3, ctx)          at 0x27EE
       SCC_start (0x4C6C0)
       -> SCDM_start(tech=3, ctx)        at 0x4C728
            SCDM_start (0xE47DC)
            tech 2 -> 0xDE284            CarPlay start
            tech 3 -> 0xDAC18            AA start
            tech 4 -> teardown           CarLife
            else   -> "unknown tech"
```

`0xDAC18` (AA start) is called from exactly one place: the tech-3 branch of
`SCDM_start`.

## The AA-over-USB wiring

**Correction from the [stock trace](stock-trace.md):** `0x50C84` reads the AOAP
state at `[ctx+0x38]`, not a USB field. The three registered callbacks are
attach (`0x5116C`), detach (`0x51284`) and a no-op periodic callback
(`0x5135C`). `0x77AF4` is the attach dispatcher that reaches `0x5116C`; the
`0x77D50` `FF/FF` branch reaches the detach handler. The earlier wording below
called `0x51284` an enumeration callback.

The ready/lost events consumed by the status callback are produced locally:
`0x1407AC` schedules the ready timer `0x140D84` (3000 ms) which emits `0x200`,
and `0x14069C`/`0x1406D8` emit `0x201` on teardown; both are forwarded by
`0xE4DF8` through the SCC status builder `0x4A570` and worker to `0x274A`.

These routines exist in the stock binary. Their presence does not prove that
the production boot and device lifecycle connect them:

1. **Bind.** The USB manager stores the bind entry `0x51364` in its handler
   slot on one branch (`0x2AAA4` loads it; the setter is called at `0x2AAAA`).
   `0x51364` calls `usbdiHostBind` (`0x76FEE`) with `0xFF/0xFF` and
   callback pointers `0x5116C`, `0x51284`, and `0x5135C` (a no-op).
   The manager slot is separate from the driver registry; the stock host
   attach dispatcher uses the first pointer (`0x5116C`); the detach
   dispatcher uses the second (`0x51284`). See the [stock trace](stock-trace.md)
   for the gate and test boundary.
2. **Attach.** `0x5116C` validates the interface descriptor and calls the AOAP
   module at `0xE569C`. That function writes the AOA handle `0xB7CE60` into the
   transport context at `+0x34` (`0xE589C`).
3. **Poll.** The AOAP helper thread `0x50C84` waits for the USB state to reach
   "accessory" (`[usb+0x38] == 1`), calls the tech callback, and on tech 3 runs
   `irtos_usb_aoap_enable(0xB7CE60, 3)`, which sends AOA `START` (`0x35`).
4. **Tech callback.** The callback installed at `0x41D2`/`0x41D4` (into
   transport `+0x5C` via the setter `0x5140C`) is `0x2BF8`, and it is
   unconditional:
   ```
   2BF8  ldr  r1, =0x003FEEC0     ; attach context pointer
   2BFC  ldr  r1, [r1]
   2BFE  movs r0, #4
   2C00  str  r0, [r1]            ; ctx flag = 4 (AA bit)
   2C08  movs r0, #3
   2C0A  blx  0x4C2CC             ; SCC_attached(3, ctx)
   ...
   2C62  movs r0, #3
   2C64  pop  {r3,r4,r5,r6,r7,pc} ; return 3
   ```
   `SCDM_handle_attach` (`0xE3CC4`) requires exactly that flag for tech 3
   (`tst r0, #4`), then records active tech 3.
5. **Second attach.** When the AOAP state at `[ctx+0x38]` becomes 4, the helper
   calls `SCC_attached(tech, ctx+0x44)` at `0x50D58` with the cached
   technology result and a separate attach record.

## USB accessory support

| Address | Role |
|---|---|
| `0xE53B0` | `irtos_usb_aoap_enable(handle, tech)`; requires `handle == 0xB7CE60` and `tech == 3`, else `Invalid tech(%d) for AOA!` |
| `0xE540C` | builds the accessory identity (`Android`, `Android Auto`, version `1.0`) |
| `0xE5530` | sends AOA `START` (request `0x35`) |
| `0xE5650` | `Failed to set device to accessory mode for %s` |
| `0x50C84` | AOAP helper polling loop |
| `0xE569C` | AOAP attach: validates the interface class/protocol, sends AOA `GET_PROTOCOL` (`0x33`), stores the handle |

## Is anything model-gated?

No model check was identified in the specific blocks above. The observed
model-nibble reads at `0xB1D398` select product-name strings:

| Reader | Use |
|---|---|
| `0x1138` | 1 -> `XAV-AX1000`, 2 -> `XAV-AX1005DB`, 3 -> `XAV-V10BT` |
| `0x4096` | same selection for the SCC friendly name |
| `0x25616` | same selection for another display name |

Region-dependent reads were also observed, including in radio code. The service
menu displays bytes from this structure as the “Destination Code” (`0xBA4D4`).
Its initialization source and any indirect influence on USB or source policy
are unresolved.

## What is still unresolved

- The bind entry `0x51364` sits next to a `TASK_USB_TEST` descriptor
  (`0x2AE00`–`0x2AE14`), and the manager writes it into its handler slot from a
  USB state machine (`0x2AAA4`). The slot is read on attach by `0x779BC` and
  re-registers `FF/FF` (see the [stock trace](stock-trace.md)). The remaining
  local questions are the attach gate's interface record, registry occupancy
  and whether the phone completes AOA.
- The phone side must support AOA and start its AA session. Nothing in this
  image can force that.
- Localized Android Auto and Apple CarPlay source labels sit next to each
  other in the string table. Their presence does not establish a menu entry.
  The source availability predicate, selection handler, and disconnect
  behavior for tech 3 remain to be traced.

## Machine check

```sh
python3 scripts/check_aa_stack.py
```

The script checks selected bytes and branch targets in the stock v1.27 sample.
It does not execute the attach paths. Other firmware versions are out of scope.

## Limits

- Static analysis and image checks only. No USB traffic, no phone, no flash.
- The USB host manager and scclib internals are mapped only at their boundaries.
- The connectivity configuration source (persistent store or MCU data) is not in
  the analysed image.
- Hardware tests are outside scope. No recovery procedure is known for the unit.

## Next

Follow the [stock-only handoff](../AGENTS.md). See the
[stage 6 review](stage6-aa-gateway.md) for the limitations of the earlier
registration experiment.
