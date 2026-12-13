# Gate 3 — Android Auto source visibility and selection

## Result

**Gate 3 is not proven; no firmware change is justified.** Stock produces the AA
ready/lost state and submits the expected app records. Static analysis now
locates a receiver for queue `0xB7A894` and part of its generic forwarding path,
but does not join those records to the source-list model or its selection
handler. The source-label strings and model predicates are present in the image,
but their descriptor mapping is still unresolved.

Baseline: stock `research/decoded/LSO1272/main_16.bin`, SHA-256
`c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0`.
The four existing fixtures passed:

- `python3 scripts/check_aa_stack.py`
- `python3 scripts/trace_usb_lifecycle.py`
- `python3 scripts/trace_aa_session.py`
- `python3 scripts/trace_stock_aa.py`

## Evidence

### Ready/lost state and app-message queue

- `0x274A` handles locally produced ready `0x200` and lost `0x201`. Ready sets
  `[0xB190AC+0x14]` and submits
  `0x2D9E8(0x82, 1, 1, 0xF)`; lost clears it and submits
  `0x2D9E8(0x203, 1, 0, 0)`. Repeated events preserve those results.
- `0x2D9E8` builds a 16-byte record: opcode at `+0`, byte at `+4`, and words at
  `+8`/`+12`. These calls use queue variable `0xB7A894`. The existing fixture
  observes these arguments but stubs the final queue send at `0x54C0`; it proves
  submission, not successful enqueue or delivery.
- In stock code, `0xCAC82` receives 16-byte records from the queue derived as
  `0xB7A810+0x84` (`0xB7A894`) through `0x2CBBC`. For the AA byte value `1`, it
  calls `0xCABA8`; under an additional current-object condition it calls
  `0xCB17A`, which forwards a record to another queue. This establishes a
  receiver and a conditional forwarding path, not which source/UI handler gets
  the record.
- A separate per-window worker (`0xCB304`, receive at `0xCB356`) reads from a
  queue in a window-like object and calls object-provided handlers. No evidence
  yet joins the `0xCAC82` forwarding destination to that worker's queue or to
  the source-selector window. `0x8D63E` is another queue receive site, using a
  different handle path.
- The `0x82` compare at `0x43E14` is in a packet-opcode dispatcher reading a
  packet byte; the matching number is not evidence of delivery from
  `0xB7A894`.

### Labels and availability/model state

- Stock localization resources contain both labels. In the English pointer
  table at `0x295A80`, entries 12 and 13 point to `0x2962D9` (“Apple CarPlay”)
  and `0x2962E7` (“Android Auto”). Other language tables also contain these
  strings, for example `0x28B366`/`0x28B374` and
  `0x28DDC1`/`0x28DDCF`.
- This proves the labels exist, not that either is attached to a visible source
  row. No join from these resource entries to the source descriptor table or
  to the ready/lost consumer has been established.
- The model-refresh code around `0x323C2`, `0x32446`, and `0x325DC` checks bit 7
  of `[0xB1D398+1]` and region `[0xB1D374] == 9`, then looks up and updates
  descriptor records including IDs `0x14`, `0x27`, and `0x28`. The status-byte
  setter is `0x31352` (record `+3`). The meaning of these IDs, the exact
  eligibility predicate, and any relationship to AA readiness are unproven;
  descriptor ID `0x14` must not be conflated with the separate AA state field
  `[0xB190AC+0x14]`.
- CarPlay remains a useful but incomplete control: `0x2ECA` and `0x34B54` read
  `[0xB190AC+0x70]`. Existing analysis identifies separate readers of `+0x14`
  at `0x2FFE6` and `0x30048`, but neither has been joined to the source menu.
  CarPlay’s `+0x70` behavior cannot establish AA’s `+0x14` visibility behavior.

### Selection and projection

- The existing projection fixture tests the stock API and an injected default
  ID list `[0, 2, 3, 4]`. With tech 3 active, IDs 3 and 4 reach `0xD9A60`, which
  maps both to resource `0x10001`; its resource-post handler is mocked.
- This proves selected API branches and resource arguments under injected
  conditions. It does **not** prove the list is the source menu, that a visible
  Android Auto row selects either ID, or that the user-selection event reaches
  `SCC_show_ui`. Source ID, technology ID, and projected-UI ID remain distinct.
- Lost-to-source removal/disable, the real availability predicate, resource
  ownership, and teardown are also unproven.

## Fixture decision and next proof

I did **not** add `.scratch/gate3_source_cases.py`. A bounded test of the current
evidence would repeat the ready/lost send assertions already covered by
`trace_aa_session.py`; a visibility test would have to invent or stub the
unjoined receiver, window destination, and source descriptor mapping. Such a
fixture could not establish Gate 3.

To close the gate, retain the real `0xB7A894` queue and join ready/lost through
`0xCAC82` to the actual source-list callback and availability predicate.
Identify the label/resource-to-descriptor mapping, then select the visible AA
row through its real UI event path and observe the correct tech-3 projection
route. Repeat ready/lost and selection controls for CarPlay (`+0x70`) and
existing USB sources. Until then, neither source visibility nor selection
routing is a proven failure or a proven success.

**Fixture boundary:** `trace_aa_session.py` mocks the final app queue send;
`trace_stock_aa.py` injects UI state/list membership and mocks resource posting.
Their passing results do not cover queue delivery, source visibility, user
selection, or window ownership.
