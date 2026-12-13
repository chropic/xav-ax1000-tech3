# Stage 6 archive: USB bind and projection experiments

**Both v1.27 images are rejected as candidates.** Their wrappers pass isolated
tests, but both overwrite the ARM entry of `SCC_show_ui` at `0x4C7F4` with Thumb
instructions. Stock code calls that entry with `BLX` at, among other places,
`0x359F6`, `0x35A22`, and `0x36C70`. The overwritten entry cannot preserve
those calls. `aa-full` also overwrites code inside the same function at
`0x4C820`. No image was flashed. Start from stock for further work.

| Artifact (local `research/poc/`, not committed) | Historical change | SHA-256 |
|---|---|---|
| `LSO1272_aabind.FIR` | Retarget `0x756E4` to a wrapper that calls `0x76F6E`, then `0x51364` if `[0xB1EFC8]` is non-null; return zero. | `cb2194f513ba8797c2e9cd0d0f2cc9cd5c017af69015f6e141a8767719629f28` |
| `LSO1272_aafull.FIR` | Same bind wrapper, plus retarget `0x2BA0` to a wrapper that calls `0x7ED4` then `0xD9A60(3, 0)`. | `3669481a34973844de8867853078510a56e4f03527237e9b5fe9d81ce76c1651` |

Historical container checks reported the original 128-byte v1.27 header,
valid main archive member CRC and rebuilt image checksums `0x4DB1944E` (bind)
and `0x4DB15C53` (full). The extracted images differ from stock by 30 and 49
bytes respectively. These are format and diff checks.

## What the archived tests cover

```sh
python3 scripts/emulate_aa_bind.py
python3 scripts/emulate_aa_bind.py --main research/poc/main_aafull.bin
python3 scripts/emulate_aa_ui.py
python3 scripts/trace_stock_aa.py --full
```

- The bind test enters the wrapper in Thumb mode and stubs both callees.
  It checks ordering, a null/non-null pointer check, return zero and
  preservation of `r4`. The wrapper can skip the bind indefinitely if no
  later init runs; it does not observe registration failure. The actual
  registry and dispatcher are exercised separately with stock code.
- The UI tests stub `0x7ED4` and `0xD9A60`. They check call order and arguments;
  `--full` also checks `+0x14=1` at entry to the mocked callee. They never
  assert a resource post, visible source entry, or displayed window.
- The direct `0xD9A60` call bypasses the SCC membership check, active-tech
  dispatch and mutex in `SCC_show_ui`. The status callback's lock ownership is
  unknown. Calling under the wrong ownership can race or deadlock; a state
  guard is not proof either way. An automatic request at ready is also
  different from selecting a source.

See [stock evidence](stock-trace.md) and the [handoff](../AGENTS.md) for the
verified branches and remaining offline work.
