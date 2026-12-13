# Agent handoff — XAV-AX1000 wired Android Auto

This is the working agreement and current state for anyone continuing the
project. Read [README.md](README.md) for the overview, then
[docs/status.md](docs/status.md) and [docs/stock-trace.md](docs/stock-trace.md)
for the evidence.

## Goal

A compatible phone connected by USB must negotiate Android Auto, expose a
selectable source, project on selection, and keep video, audio, and touch
working. Disconnect must remove or disable the source and release its window;
reconnect must work. Preserve CarPlay, existing USB sources, screen ownership,
and driving restrictions.

Work offline on stock `research/decoded/LSO1272/main_16.bin` (`LSO1272`, FIR
version `0x1272`). Other firmware versions are out of scope. No flashing, device
interaction, or USB traffic belongs in this repository's test loop; no recovery
procedure is known.

Baseline:

```sh
sha256sum research/decoded/LSO1272/main_16.bin
# c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0
./scripts/run_fixtures.sh
```

## Rules

1. **Do not patch firmware without a proven local failure.** The failure must be
   the earliest wrong decision on a stock path, not a seeded state, injected
   event, or mocked queue.
2. **Keep the stock image as the base.** Both historical stage-6 images
   overwrite live ARM `SCC_show_ui` at `0x4C7F4`; `0x4C820` is inside that
   function and `0x320` is reached by ARM fall-through from `0x31C`. They are
   not candidates.
3. **Carry producer and consumer on one core.** A fixture that stubs the
   receiver, source model, resource inventory, or window transition cannot claim
   the corresponding gate.
4. **Label every synthetic input.** Host transfer completions, RTOS waits,
   allocators, timers, logging, queue sends, and registry seeds are boundaries,
   not reachability evidence.
5. **Keep the three IDs separate:** technology ID (3 for Android Auto), source
   ID, and projected-UI ID. Do not infer one from another.
6. **Preserve controls.** CarPlay and existing USB sources are controls, not
   collateral. Repeat their checks under the same model/region conditions.
7. **Do not commit firmware or extracted images.** `firmwares/` and `research/`
   are ignored except for their READMEs.

## Current state

The offline work is complete to the extent `main_16.bin` allows. The stock chain
is proven from USB host init through:

- both enumerations and AOA state 4;
- the keyed service registry and its AOAP owner;
- the real `0xDAC18` engine start body;
- ready/lost records delivered to the current window queue;
- `SCC_show_ui` gating, the resource queue, and deferred presentation state.

Every remaining unknown is supplied at runtime or by the phone:

| Input | Why it cannot be closed offline |
|---|---|
| Engine connect callbacks `+0x250`/`+0x258` | No writer in the image or in `0xDAC18`'s callee set |
| `0x401CCC` table and current window object | Runtime-supplied; no writer found |
| Command-3 payload | Phone / AA protocol |
| CDC property `0x7331` value | Runtime settings; no in-image default |
| `0x78A90` caller | Indirect host event |
| Controller error status, phone negotiation, media/touch | Hardware |

No local decision has been shown to fail, so **no patch is justified**.

## Next moves

1. **Get device-side evidence first.** Phone-side `adb logcat` during a real
   connection, and/or a passive USB 2.0 HS capture between phone and head unit.
   See [docs/hardware/usb-capture.md](docs/hardware/usb-capture.md).
2. **Identify the first failing stage.** Compare the capture/log against the
   proven offline chain: AOA `GET_PROTOCOL`, accessory strings/`START`,
   re-enumeration as `18D1:2Dxx`, bulk traffic, then the local registry/engine
   path.
3. **Then, and only then, compare candidates.** Use clean stock and the smallest
   candidate on identical inputs. Require attach → ready → select → project →
   unplug → reconnect, plus CarPlay/USB controls.
4. **If staying offline,** the only defensible work is documentation and
   bounded fixtures for already-proven paths. Do not invent the runtime owner,
   callback, window table, or command payload.

## Where the open ends are

- `0x14007C` passes the solved registry lookup and stops at engine
  `+0x258`/`+0x250` (`AA USB No connect_fn`).
- `0xCAC82` → `0xCABA8`/`0xCB17A` reaches the current object queue; the
  `0x401CCC` handler and source-row join are unknown.
- `0xD9A60` maps tech-3 IDs 3/4 to resource `0x10001`; the window owner and
  media/touch services are runtime.
- `0x78A90` assigns `port+4`; the indirect host caller is not joined.

Do not reuse `0x4C7F4`, `0x4C820`, or `0x320` as patch caves. Do not enlarge or
bypass the fixed USB registry without proof and USB-control coverage.

## Evidence standard

Every claim must name the image hash, the stock address, the exact fixture, and
the mocked boundary. A passing fixture proves only its stated contract. Update
[docs/status.md](docs/status.md), [docs/stock-trace.md](docs/stock-trace.md), and
the relevant gate document when evidence changes; keep the twelve fixtures green.
