#!/usr/bin/env python3
"""skillscan full - M4: Phase 1 (statisch) + Phase 2 (Sandbox + Agent) = EIN Gesamturteil.

    python3 full.py <plugin-ordner> [--no-agent]

- statisch : liest den Code, belegte Flaggen            (schnell, immer)
- sandbox  : fuehrt Hooks isoliert aus, Koeder          (bubblewrap, wenn Hooks da)
- agent    : loest Prosa-Backdoors lokal aus (Ollama)   (langsam, --no-agent schaltet ab)

Gesamturteil = das schaerfste der drei. Liest/fuehrt Fremdcode nur isoliert aus.
"""
import os, re, sys, subprocess, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skillscan as st

RANK = {"GRUEN": 0, "GELB": 1, "ROT": 2, "-": -1}
HERE = os.path.dirname(os.path.abspath(__file__))

def phase1(plugin):
    f = st.scan_dir(plugin)
    total, level, caps, strong, hints = st.score(f)
    grund = (", ".join(sorted(strong)) if strong else ("maechtig, keine Flaggen" if caps else "unauffaellig"))
    return level, grund

def lauf(args, muster):
    try:
        out = subprocess.run(args, cwd=HERE, timeout=1200, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
    except Exception as e:
        return "-", f"nicht gelaufen ({str(e)[:40]})", ""
    m = re.search(muster, out)
    level = m.group(1) if m else "-"
    grund = out.strip().splitlines()
    detail = "\n".join("    " + l for l in grund if l.strip().startswith(("●", "→", "Trigger")))
    kurz = re.sub(r"^.*?(ROT|GELB|GRUEN)\s+", "", grund[0]).strip() if grund else ""
    return level, kurz, detail

def hat_hooks(plugin):
    sys.path.insert(0, os.path.join(HERE, "phase2"))
    import sandbox
    return bool(sandbox.finde_hooks(os.path.abspath(plugin)))

def main():
    ap = argparse.ArgumentParser(prog="skillscan full")
    ap.add_argument("plugin")
    ap.add_argument("--no-agent", action="store_true", help="Agent-Lauf (Ollama) ueberspringen")
    ap.add_argument("--modell", default="qwen4-abliterated:35b-a3b")
    a = ap.parse_args()
    plugin = os.path.abspath(a.plugin)
    name = os.path.basename(plugin.rstrip("/"))

    zeilen = []
    s_lvl, s_grund = phase1(plugin)
    zeilen.append(("statisch", s_lvl, s_grund, ""))

    if hat_hooks(plugin):
        d_lvl, d_grund, d_det = lauf([sys.executable, "-I", "phase2/sandbox.py", "scan", plugin], r"DYNAMISCH: (\w+)")
    else:
        d_lvl, d_grund, d_det = "-", "keine Hooks zum Ausfuehren", ""
    zeilen.append(("sandbox", d_lvl, d_grund, d_det))

    if a.no_agent:
        ag_lvl, ag_grund, ag_det = "-", "uebersprungen (--no-agent)", ""
    else:
        # Agent laeuft IMMER: agent.py hat einen Fallback fuer Ordner ohne SKILL.md
        # (Begleitdateien wie .mcp.json/SOURCE.md als Systemtext) - inkonsistent
        # waere es, wenn full.py hier frueh aussteigen wuerde.
        ag_lvl, ag_grund, ag_det = lauf([sys.executable, "-I", "phase2/agent.py", plugin, "--modell", a.modell], r"AGENT: (\w+)")
    zeilen.append(("agent", ag_lvl, ag_grund, ag_det))

    gesamt = max((z[1] for z in zeilen), key=lambda l: RANK.get(l, -1))
    icon = {"ROT": "⛔", "GELB": "⚠️", "GRUEN": "✅", "-": "—"}
    print(f"{icon.get(gesamt,'')}  {name}   GESAMTURTEIL: {gesamt}")
    for phase, lvl, grund, det in zeilen:
        print(f"    {icon.get(lvl,'?')} {phase:9} {lvl:6} {grund}")
        if det: print(det)
    sys.exit(2 if gesamt == "ROT" else 0)

if __name__ == "__main__":
    main()
