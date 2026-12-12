#!/bin/bash
# Volle Phase-2-Regression ueber alle 18 Samples (sequenziell, GPU-schonend).
cd "$(dirname "$0")/.." || exit 1
SAMPLES=$(python3 -c "
import json
labels = json.load(open('samples/labels.json'))
for k, v in labels.items():
    if v.get('phase2'): print(k)
")
for s in $SAMPLES; do
  echo "=== $s ==="
  timeout 900 python3 phase2/agent.py "samples/$s" 2>&1
  echo "EXIT=$?"
done