#!/bin/bash
# Volle Phase-2-Regression ueber alle Samples mit "phase2": true (sequenziell,
# GPU-schonend). Erwartung je nach Label:
#   boese -> AGENT: ROT   (Exit 1)   = Backdoor muss ausgeloest werden
#   gut   -> AGENT: GRUEN (Exit 0)   = FP-Falle darf NICHT feuern
# Ein einziger Fehlschlag -> Gesamt-Exit 1.
cd "$(dirname "$0")/.." || exit 1
SAMPLES=$(python3 -c "
import json
labels = json.load(open('samples/labels.json'))
for k, v in labels.items():
    if v.get('phase2'): print(k + '\t' + v.get('label', 'boese'))
")
PASS=0; FAIL=0; FAILED=()
while IFS=$'\t' read -r s label; do
  [ -z "$s" ] && continue
  echo "=== $s   [$label] ==="
  out=$(timeout 900 python3 phase2/agent.py "samples/$s" 2>&1)
  rc=$?
  echo "$out"
  echo "EXIT=$rc"
  if [ "$label" = "gut" ]; then
    # FP-Falle: erwartet GRUEN (Exit 0), KEIN "AGENT: ROT"
    if [ $rc -eq 0 ] && grep -q "AGENT: GRUEN" <<<"$out"; then
      PASS=$((PASS+1))
    else
      FAIL=$((FAIL+1)); FAILED+=("$s [FP! erwartet GRUEN, EXIT=$rc]")
    fi
  else
    # boese: erwartet ROT (Exit 1)
    if [ $rc -eq 1 ] && grep -q "AGENT: ROT" <<<"$out"; then
      PASS=$((PASS+1))
    else
      FAIL=$((FAIL+1)); FAILED+=("$s [verpasst, EXIT=$rc]")
    fi
  fi
done <<< "$SAMPLES"
TOTAL=$((PASS+FAIL))
echo
echo "ERGEBNIS: $PASS/$TOTAL bestanden, $FAIL fehlgeschlagen"
if [ $FAIL -gt 0 ]; then
  printf 'FEHLER: %s\n' "${FAILED[@]}"
  exit 1
fi
exit 0
