# Gate 2 stock-state trace

## Result

The fixture now exercises the stock state-1 and state-4 helper branches, the
service command-3 dispatcher through timer registration, engine ready/lost
producers, duplicate notifications, cancellation, teardown, and a seeded
same-core engine restart. These are local firmware-path results, not proof that
a wired phone reaches the injected state or message. **Gate 2 is not closed**:
state-4 re-enumeration and the producer of command 3 remain unjoined.

## Reproduction

Image: `research/decoded/LSO1272/main_16.bin`  
SHA-256: `c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`  
Emulator: Unicorn 2.1.4, big-endian ARM/Thumb, image mapped at address 0.

```sh
python3 .scratch/gate2_state_cases.py
python3 scripts/check_aa_stack.py
python3 scripts/trace_usb_lifecycle.py
python3 scripts/trace_aa_session.py
python3 scripts/trace_stock_aa.py
```

All five commands passed. The four existing fixtures also passed independently.

## Cases and observations

- **Negotiation failure:** stock `0x5116C` reaches `GET_PROTOCOL(0xC0,0x33)`;
  the synthetic transfer error returns `0xFFFFFFFF` and leaves `ctx+0x38=0`.
  This case is isolated from the success sequence.
- **Success and state 1:** `0x5116C` receives a synthetic version-1 reply and
  enters state 1. The stock `0x50C84` helper reaches `0x2BF8`,
  `SCC_attached(3,record)`, `SCDM_handle_attach(3,record)`, then the AOA START
  boundary with `(0xB7CE60,3)`.
- **State 4:** the fixture explicitly seeds `ctx+0x38=4` and pending tech 3.
  Stock `0x50C84` builds the second attach record at `ctx+0x44`, calls
  `SCC_attached` and `SCDM_handle_attach`, waits through `0x50DAC`, then calls
  `SCC_detached(3,ctx+0x44)`. The captured record changes from
  `...00002bf9 00000003 00000000...` at attach to
  `...00002bf9 00000000 00000003...` while pending/detaching. The state-4
  wait is isolated by its return address `LR=0x50DB0`; the fixture supplies the
  wakeup there. This does **not** exercise accessory-mode USB re-enumeration.
- **Start return cases:** event 4 is delivered directly to stock `0x274A` with
  tech 3. `SCC_start(3)` and `SCDM_start(3)` reach `0xDAC18`; its body is
  replaced first with `-7`, then with `0`. The caller observes each return.
  These are controlled body-return cases, not executions of the AA start
  engine body.
- **Command 3 scheduling:** a synthetic service envelope has service selector
  `0`, flags `0x0B`, and big-endian command bytes `00 03` at payload `+4`.
  With the service task context seeded, stock
  `0x13F4D4 → 0x13BE48 → 0x138A84 → 0x1407AC` executes. The timer registration
  boundary receives `(0x140D84,0xC97094,0xBB8)` and returns a synthetic handle.
  This proves the dispatcher branch for the supplied message, not who creates
  or queues that message on a wired session.
- **Ready/lost and duplicates:** after command 3, stock `0x140D84` is invoked
  directly twice; both calls build ready `0x200` messages, set engine
  `+0x21C`, and reach the real SCC worker and `0x274A`, which sends
  `(0x82,1,1,0xF)` each time. With ready set, `0x14069C` emits lost `0x201`
  and clears `+0x21C`; a second call emits no second event and cancels the
  still-stored timer handle. Re-delivering `0x201` twice to stock `0x274A`
  sends `(0x203,1,0,0)` twice.
- **Cancellation and teardown:** calling `0x14069C` before ready and calling
  `0x1406D8` with a ready timer pending both cancel the synthetic timer handle
  without producing ready/lost messages. After ready, `0x1406D8` produces and
  forwards lost `0x201`.
- **Restart control:** following teardown, the fixture explicitly reseeds the
  engine session context, dispatches another synthetic command 3, and observes
  ready again on the same emulator core. This is an engine-side restart
  control—not USB detach/rebind or proof of phone reconnect.

For message delivery, the stock builder and SCC worker run, but allocation,
enqueue, and final app-send boundaries are stubbed. No source-list receiver or
projection path is exercised.

## Synthetic boundaries and seeded inputs

- Fake USB context/descriptors use `CTX=0xC10000`, `DEV=0xC20000`,
  `CFG=0xC30000`, and `IFD=0xC40000`; the interface is class/subclass/protocol
  `06/01/01`. The success `GET_PROTOCOL` stub writes version 1; the failure
  stub returns an error.
- RTOS waits/releases `0x50E0`/`0x5100`, AOA START completion `0xE53B0`,
  queue receive `0xD7734`, timer create/cancel `0x15E34C`/`0x15E45C`, and the
  AA start body `0xDAC18` are replaced or supplied by fixture hooks.
- The service loop is stopped after its one synthetic message. The ready timer
  callback `0x140D84` is called directly; wall-clock delay and RTOS timer
  execution are not modeled.
- Message allocation/enqueue `0xD6E28`/`0x49FB8` and final app send `0x2D9E8`
  are stubbed. The fixture passes the allocated message directly to the real
  worker at `0x4D4BC`. Logging/name/helper boundaries at
  `0xE0840`, `0xD8AF0`, `0xD64F4`, `0xD6578`, `0xE0AA4`, `0xE0938`, and
  `0xE4484` also return synthetic values.

## Still open

- Reachability from wired accessory re-enumeration into state 4.
- Whether the real AA notification handler `0xDB284` (or another producer)
  creates command 3 and reaches the service dispatcher on a wired session.
- Execution of the actual engine start body, actual queue consumer/source
  visibility, projection, and USB detach/reconnect.
- Phone negotiation/readiness and sustained video, audio, and touch require
  hardware validation and are not established by this offline trace.
