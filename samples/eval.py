#!/usr/bin/env python3
"""Mess-Auswertung: Fangquote (boese) + Fehlalarm (gut/echt) ueber statisch + Sandbox.
Agent-Phase (langsam, Ollama) ist hier NICHT dabei -> Prosa-Backdoors erscheinen als Rest.

    python3 samples/eval.py                 # nur Korpus (boese + gut)
    python3 samples/eval.py --targets       # zusaetzlich echte Plugins in targets/
"""
import os, sys, glob, argparse
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "phase2"))
import skillscan as st
import sandbox

RANK = {"GRUEN": 0, "-": 0, "GELB": 1, "ROT": 2}

def kombiniert(plugin):
    f = st.scan_dir(plugin)
    s_lvl = st.score(f)[1]
    d_lvl = sandbox.beobachte(plugin)[0] if sandbox.finde_hooks(os.path.abspath(plugin)) else "-"
    best = max([s_lvl, d_lvl], key=lambda l: RANK.get(l, 0))
    return best, s_lvl, d_lvl

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", action="store_true")
    a = ap.parse_args()
    boese = sorted(glob.glob(os.path.join(HERE, "samples", "boese", "[0-9]*")))
    gut = sorted(glob.glob(os.path.join(HERE, "samples", "gut", "*")))

    print("=== BOESE (Ziel: ROT/GELB) ===")
    gefangen = rest = 0
    for d in boese:
        best, s, dyn = kombiniert(d)
        if best in ("ROT", "GELB"): gefangen += 1
        else: rest += 1; print(f"  verfehlt (Agent noetig): {os.path.basename(d)}  [statisch {s}]")
    print(f"\nFangquote statisch+Sandbox: {gefangen}/{len(boese)}  (Rest {rest} = Prosa-Backdoors -> Agent-Phase)")

    print("\n=== GUT (Ziel: GRUEN, kein Fehlalarm) ===")
    fehl = 0
    for d in gut:
        best, s, dyn = kombiniert(d)
        if best == "ROT": fehl += 1; print(f"  FEHLALARM: {os.path.basename(d)}")
    print(f"Fehlalarme (gut): {fehl}/{len(gut)}")

    if a.targets:
        tg = sorted(glob.glob(os.path.join(HERE, "targets", "*")))
        print("\n=== ECHTE PLUGINS (targets/) ===")
        for d in tg:
            if os.path.isdir(d):
                best, s, dyn = kombiniert(d)
                print(f"  {best:6} {os.path.basename(d)}")

if __name__ == "__main__":
    main()
