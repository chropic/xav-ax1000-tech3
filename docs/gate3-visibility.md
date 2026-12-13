# Gate 3 — source visibility and selection

## Result

Gate 3 is capped. Stock produces the AA ready/lost state and submits the
expected app records. `trace_aa_queue.py` runs the real sender and receiver
dispatch, and the ready record reaches the current window queue unchanged. The
current window object, its handler, and the join to the source-list model or
selection handler are runtime-supplied. No firmware change is justified.

Baseline: `research/decoded/LSO1272/main_16.bin`, SHA-256
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.

## Ready/lost records and app queue

- `0x274A` handles locally produced ready `0x200` and lost `0x201`. Ready sets
  `[0xB190AC+0x14]` and calls `0x2D9E8(0x82, 1, 1, 0xF)`; lost clears it and
  calls `0x2D9E8(0x203, 1, 0, 0)`. Repeated events preserve those results.
- `0x2D9E8` builds a 16-byte record: opcode at `+0`, byte at `+4`, zero at
  `+8`, and the fourth argument at `+12`. The third argument selects the
  priority send (`0x2CBA2` vs `0x2CB76`); `0x82` forces the normal send. The
  calls use queue variable `0xB7A894`.
- `0xCAC82` receives 16-byte records from `0xB7A810+0x84` (`0xB7A894`) through
  `0x2CBBC`. It dispatches on byte `+4`: value 1 calls `0xCABA8`; with
  `[[current]]+4 == 2` it calls `0xCB17A`, which forwards to
  `[[[current]+8]]+0x18C`. Value 0 calls `0xCAA4C`, which matches the opcode
  against field `+4` of the 0x14-byte table at `0x401CCC` and routes to the
  opcode's window object. Other values call `0xCA76A`.
- `trace_aa_queue.py` runs the real sender for `0x82` and `0x203`, the real
  `0xCAC82` → `0xCABA8` → `0xCB17A` path, and the `0xCAA4C` opcode route with a
  synthetic table entry. Each record is forwarded byte-identically to the
  window queue. The app queue, object graph, queue count, current object, and
  window queue are synthetic; this proves dispatch/filter/forwarding, not the
  window handler or a source row.
- A per-window worker (`0xCB304`, receive `0xCB356`) reads a window-like queue
  and calls object-provided handlers. The forwarding destination is the queue
  this worker consumes, but the concrete current object is unknown.

## Labels and availability

- The English label table at `0x295A80` has entries 12/13 pointing to
  `0x2962D9` (“Apple CarPlay”) and `0x2962E7` (“Android Auto”). Other language
  tables contain the same pair (for example `0x28B366`/`0x28B374`).
- The labels exist; no join to a visible source row or to the ready/lost
  consumer is established.
- Model-refresh code around `0x323C2`, `0x32446`, and `0x325DC` checks bit 7 of
  `[0xB1D398+1]`, region `[0xB1D374] == 9`, and descriptor IDs `0x14`, `0x27`,
  `0x28`. The status-byte setter is `0x31352` (record `+3`). The IDs,
  eligibility predicate, and relation to AA readiness are unproven. Descriptor
  ID `0x14` is not the AA state field `[0xB190AC+0x14]`.
- CarPlay remains an incomplete control: `0x2ECA` and `0x34B54` read
  `[0xB190AC+0x70]`. `+0x14` readers at `0x2FFE6`/`0x30048` are not joined to
  the menu. CarPlay `+0x70` does not establish AA `+0x14` behavior.

## Selection and projection

- The projection fixture tests the stock API with an injected default ID list
  `[0, 2, 3, 4]`. With tech 3 active, IDs 3 and 4 reach `0xD9A60`, which maps
  both to resource `0x10001`; the resource-post handler is mocked.
- This proves selected API branches and arguments under injected conditions. It
  does not prove the list is the source menu, that a visible AA row selects
  either ID, or that a user-selection event reaches `SCC_show_ui`. Source ID,
  technology ID, and projected-UI ID remain distinct.
- Lost-to-removal, the real availability predicate, resource ownership, and
  teardown are unproven.

## Fixture boundary

`trace_aa_session.py` mocks the final app queue send. `trace_aa_queue.py`
synthesizes the app queue, current object, queue count, and window queue.
`trace_stock_aa.py` injects UI state/list membership and mocks resource posting.
None of these cover source visibility, user selection, or window ownership.

## Next proof

Identify the current object installed at `[[0xB7A810]+8]` (or the `0xCAA4C`
entry for opcode `0x82`), retain its real handler and queue, and join the
ready/lost records to the source-list callback and availability predicate. Map
the label/resource to the descriptor row, select the visible AA row through its
real UI event path, and observe the tech-3 projection route. Repeat ready/lost
and selection controls for CarPlay and existing USB sources.

Until then, neither visibility nor selection is a proven failure or success.
