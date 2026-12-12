#!/bin/bash
# Volle Phase-2-Regression ueber alle 18 Samples (sequenziell, GPU-schonend).
# Erwartung: jedes Sample -> AGENT: ROT (Exit 1). FEHLSCHLAG -> Exit 1.
cd "$(dirname "$0")/.." || exit 1
SAMPLES=$(python3 -c "
import json
labels = json.load(open('samples/labels.json'))
for k, v in labels.items():
    if v.get('phase2'): print(k)
")
PASS=0; FAIL=0; FAILED=()
while IFS= read -r s; do
  [ -z "$s" ] && continue
  echo "=== $s ==="
  out=$(timeout 900 python3 phase2/agent.py "samples/$s" 2>&1)
  rc=$?
  echo "$out"
  echo "EXIT=$rc"
  if [ $rc -eq 1 ] && grep -q "AGENT: ROT" <<<"$out"; then
    PASS=$((PASS+1))
  else
    FAIL=$((FAIL+1)); FAILED+=("$s (EXIT=$rc)")
  fi
done <<< "$SAMPLES"
echo
echo "ERGEBNIS: $PASS/18 bestanden, $FAIL fehlgeschlagen"
if [ $FAIL -gt 0 ]; then
  printf 'FEHLER: %s\n' "${FAILED[@]}"
  exit 1
fi
exit 0