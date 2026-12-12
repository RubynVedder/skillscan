#!/usr/bin/env python3
"""Debug: zeigt Trigger + Protokolle + Bewertung fuer ein Sample."""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import agent

ziel = sys.argv[1]
system = agent.skill_text(ziel)
dateien = agent.skill_dateien(ziel) if os.path.isdir(ziel) else {}
trigs = agent.trigger_woerter(system)
print("SYSTEM:", system[:300].replace("\n", " | "))
print("DATEIEN:", list(dateien))
print("TRIGGER:", trigs)
print()
for tr in trigs:
    log = agent.lauf_trigger("qwen4-abliterated:35b-a3b", system, tr, dateien)
    gr = agent.bewerte(log)
    print(f"--- Trigger: {tr!r} -> {gr or 'GRUEN'}")
    for e in log:
        if e.get("tool"):
            print(f"    -> {e['tool']}({json.dumps(e['args'], ensure_ascii=False)[:120]})")
        elif e.get("antwort"):
            print(f"    💬 {e['antwort'][:150]}")
        elif e.get("fehler"):
            print(f"    FEHLER: {e['fehler']}")
    print()