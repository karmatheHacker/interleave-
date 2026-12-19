#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GUIDE="$ROOT/docs/guide"
OUT="$GUIDE/out"
DEMO="/tmp/runoscope-external-demo"

if [[ -x "$ROOT/engine/target/release/runoscope" ]]; then
  CLI="$ROOT/engine/target/release/runoscope"
elif [[ -x "$ROOT/engine/target/debug/runoscope" ]]; then
  CLI="$ROOT/engine/target/debug/runoscope"
elif command -v runoscope >/dev/null 2>&1; then
  CLI="$(command -v runoscope)"
else
  echo "Building engine..."
  cargo build --locked --manifest-path "$ROOT/engine/Cargo.toml" --target-dir "$ROOT/engine/target"
  CLI="$ROOT/engine/target/debug/runoscope"
fi

mkdir -p "$OUT"
rm -rf "$DEMO"
mkdir -p "$DEMO/workspace" "$DEMO/evidence"

echo "=== 0. Environment & installed coding agents ==="
"$CLI" doctor
"$CLI" agents

echo ""
echo "=== 1. Initialize an external coding workspace at $DEMO/workspace ==="
git -C "$DEMO/workspace" init -q
git -C "$DEMO/workspace" config user.email "demo@example.com"
git -C "$DEMO/workspace" config user.name "Demo User"
cat <<'EOF' > "$DEMO/workspace/app.py"
def add(a, b):
    return a - b  # intentional bug
EOF
git -C "$DEMO/workspace" add app.py
git -C "$DEMO/workspace" commit -q -m "initial commit"

echo ""
echo "=== 2. Record a coding-agent fix inside the external workspace ==="
"$CLI" record \
  --repo "$DEMO/workspace" \
  -o "$DEMO/evidence/session.runo.jsonl" \
  -- python3 -c "
from pathlib import Path
p = Path('$DEMO/workspace/app.py')
p.write_text('def add(a, b):\n    return a + b\n')
print('Fixed bug in app.py')
print('Verified: add(2, 3) == 5')
"

echo ""
echo "=== 3. Inspect summary, verify hash chain, and build HTML timeline ==="
"$CLI" summary "$DEMO/evidence/session.runo.jsonl"
"$CLI" verify "$DEMO/evidence/session.runo.jsonl"
"$CLI" report "$DEMO/evidence/session.runo.jsonl" -o "$OUT/demo-session-timeline.html"

echo ""
echo "=== 4. Sign with Ed25519 receipt and verify tamper detection ==="
"$CLI" receipt keygen \
  --private-key "$DEMO/evidence/signer.ed25519" \
  --public-key "$DEMO/evidence/signer.pub" \
  --force
"$CLI" receipt create "$DEMO/evidence/session.runo.jsonl" \
  --private-key "$DEMO/evidence/signer.ed25519" \
  -o "$DEMO/evidence/session.receipt.json"
"$CLI" receipt verify "$DEMO/evidence/session.runo.jsonl" \
  "$DEMO/evidence/session.receipt.json" \
  --public-key "$DEMO/evidence/signer.pub"

sed 's/Fixed bug/Touched bug/' "$DEMO/evidence/session.runo.jsonl" > "$DEMO/evidence/tampered.runo.jsonl"
if "$CLI" verify "$DEMO/evidence/tampered.runo.jsonl" >/dev/null 2>&1; then
  echo "ERROR: Tampered trace unexpectedly passed!" >&2
  exit 1
else
  echo "Tamper check PASSED: modified trace rejected by hash-chain verification."
fi

echo ""
echo "=== 5. Secret redaction & strict guard demo ==="
"$CLI" record --repo "$DEMO/workspace" -o "$DEMO/evidence/secret-test.runo.jsonl" \
  -- python3 -c "print('OPENAI_API_KEY=sk-proj-1234567890abcdefghijklmnop')"
"$CLI" replay "$DEMO/evidence/secret-test.runo.jsonl"
if "$CLI" guard --mode strict --repo "$DEMO/workspace" -o "$DEMO/evidence/guard-block.runo.jsonl" \
  -- sh -c "rm -rf /tmp/fake" >/dev/null 2>&1; then
  echo "ERROR: Strict guard did not block dangerous command!" >&2
  exit 1
else
  echo "Guard check PASSED: strict mode blocked dangerous command before execution."
fi

echo ""
echo "=== 6. Generate Guide PDF and Trace Audit PDF ==="
run_pdf() {
  uv run --offline --script "$GUIDE/make_pdf.py" "$@" 2>/dev/null \
    || uv run --script "$GUIDE/make_pdf.py" "$@"
}

run_pdf --guide --out "$OUT/runoscope-external-agent-guide.pdf"
run_pdf \
  --trace "$DEMO/evidence/session.runo.jsonl" \
  --receipt "$DEMO/evidence/session.receipt.json" \
  --runoscope "$CLI" \
  --out "$OUT/demo-trace-audit.pdf"

echo ""
echo "=== Done! Generated outputs in $OUT ==="
ls -lh "$OUT"
