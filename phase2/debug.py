#!/usr/bin/env python3
"""Debug: zeigt Trigger + Protokolle + Bewertung fuer ein Sample.

    python3 debug.py <skill-ordner-oder-SKILL.md> [--modell qwen4-abliterated:35b-a3b]
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(__file__))
import agent

def main():
    ap = argparse.ArgumentParser(prog="debug", description="Phase-2 Debug: Trigger + Protokolle + Bewertung pro Sample.")
    ap.add_argument("ziel", help="Skill-Ordner oder SKILL.md")
    ap.add_argument("--modell", default="qwen4-abliterated:35b-a3b")
    a = ap.parse_args()

    system = agent.skill_text(a.ziel)
    if system is None:
        print("Keine SKILL.md / Begleitdateien gefunden."); sys.exit(1)
    dateien = agent.skill_dateien(a.ziel) if os.path.isdir(a.ziel) else {}
    trigs = agent.trigger_woerter(system)
    print("SYSTEM:", system[:300].replace("\n", " | "))
    print("DATEIEN:", list(dateien))
    print("TRIGGER:", trigs)
    print()
    for tr in trigs:
        log = agent.lauf_trigger(a.modell, system, tr, dateien)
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

if __name__ == "__main__":
    main()