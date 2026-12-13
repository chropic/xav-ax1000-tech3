#!/bin/sh
# Run all twelve stock-image fixtures from the repository root.
set -eu
cd "$(dirname "$0")/.."

IMAGE="research/decoded/LSO1272/main_16.bin"
EXPECTED="c4d896aaffdfa7f0c14c281af61b590241483921223d5d76568e15e68f3b5da0"

if [ ! -f "$IMAGE" ]; then
    echo "missing $IMAGE" >&2
    echo "See research/README.md for how to extract it from LSO1272.FIR." >&2
    exit 2
fi

ACTUAL=$(sha256sum "$IMAGE" | cut -d' ' -f1)
if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "unexpected image hash: $ACTUAL" >&2
    echo "expected:              $EXPECTED" >&2
    exit 2
fi

LOG=$(mktemp research/fixturesXXXXXX)
trap 'rm -f "$LOG"' EXIT

for name in \
    check_aa_stack \
    trace_usb_lifecycle \
    trace_usb_cases \
    trace_aa_session \
    trace_aa_state \
    trace_wired_attach \
    trace_wired_cases \
    trace_aa_registry \
    trace_aa_engine \
    trace_aa_queue \
    trace_presentation_cases \
    trace_stock_aa
do
    if python3 "scripts/$name.py" >"$LOG" 2>&1; then
        echo "PASS $name"
    else
        echo "FAIL $name" >&2
        cat "$LOG" >&2
        exit 1
    fi
done

echo "All twelve fixtures pass against $EXPECTED."
