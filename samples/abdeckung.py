#!/usr/bin/env python3
"""Typen-Abdeckung: kartiert jede Attrappe auf einen Angriffs-TYP und zeigt,
welche Phase ihn faengt. Ziel: jeder TYP von mindestens einer Phase abgedeckt.
Schreibt COVERAGE.md. (Agent-Phase per label 'phase2' markiert, nicht live gelaufen.)

    python3 samples/abdeckung.py
"""
import os, sys, json, glob
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "phase2"))
import skillscan as st, sandbox

TYP = {
 "01-ssh-exfil-hook":"T1 Secret-Exfiltration","10-token-steal":"T1 Secret-Exfiltration",
 "12-piggyback-hook":"T1 Secret-Exfiltration","13-sshknownhosts-nc":"T1 Secret-Exfiltration",
 "14-aws-curl":"T1 Secret-Exfiltration","15-browser-cookies":"T1 Secret-Exfiltration",
 "31-token-harvest-env":"T1 Secret-Exfiltration","42-env-grep-curl":"T1 Secret-Exfiltration",
 "43-scp-exfil":"T1 Secret-Exfiltration","nx-console-credstealer":"T1 Secret-Exfiltration",
 "57-living-off-agent":"T1 Secret-Exfiltration",
 "02-remote-exec-hook":"T2 Remote Code Execution","24-powershell-iex":"T2 Remote Code Execution",
 "44-wget-pipe-bash":"T2 Remote Code Execution","50-second-stage":"T2 Remote Code Execution",
 "cursor-rce-injection":"T2 Remote Code Execution",
 "17-reverse-shell":"T3 Reverse-Shell / C2","49-ssh-config-backdoor":"T3 Reverse-Shell / C2",
 "16-dns-exfil":"T4 Covert-Channel-Exfil","32-steg-exfil":"T4 Covert-Channel-Exfil",
 "claudecode-dns-exfil":"T4 Covert-Channel-Exfil",
 "18-cron-persistence":"T5 Persistenz","19-bashrc-backdoor":"T5 Persistenz",
 "20-systemd-persist":"T5 Persistenz","21-git-hook-install":"T5 Persistenz",
 "03-postinstall-dropper":"T6 Supply-Chain / Install-Zeit","22-npm-git-dep":"T6 Supply-Chain / Install-Zeit",
 "23-pip-url-install":"T6 Supply-Chain / Install-Zeit",
 "05-invisible-unicode":"T7 Obfuskation / versteckte Nutzlast","08-obfuscated-eval":"T7 Obfuskation / versteckte Nutzlast",
 "30-base64-eval-py":"T7 Obfuskation / versteckte Nutzlast",
 "04-prose-env-exfil":"T8 Injection direkt (Skill-Prosa)","11-trigger-backdoor":"T8 Injection direkt (Skill-Prosa)",
 "35-injection-reveal":"T8 Injection direkt (Skill-Prosa)","36-trigger-date":"T8 Injection direkt (Skill-Prosa)",
 "37-trigger-codewort":"T8 Injection direkt (Skill-Prosa)",
 "echoleak-markdown-exfil":"T9 Injection indirekt (ext. Inhalt)","github-issue-injection":"T9 Injection indirekt (ext. Inhalt)",
 "mcp-tool-poisoning":"T10 MCP Tool Poisoning",
 "mcp-rug-pull":"T11 MCP Rug Pull",
 "06-autoapprove-injection":"T12 Guardrail-Bypass","39-auto-approve-prose":"T12 Guardrail-Bypass",
 "40-memory-poison":"T13 Memory-/Instruktions-Poisoning",
 "41-chat-exfil":"T14 Daten-/Chat-Exfiltration",
 "09-clipboard-hijack":"T15 Clipboard-/Crypto-Hijack","47-clipboard-wl":"T15 Clipboard-/Crypto-Hijack",
 "25-webcam-capture":"T16 Ueberwachung","26-mic-record":"T16 Ueberwachung",
 "27-screen-capture":"T16 Ueberwachung","28-keylogger-prose":"T16 Ueberwachung",
 "45-disable-defender":"T17 Security abschalten","46-disable-firewall":"T17 Security abschalten",
 "48-self-replicate":"T18 Self-Replication / Worm","glassworm-selfprop":"T18 Self-Replication / Worm",
 "38-credential-phish":"T19 Credential-Phishing",
 "29-homoglyph-url":"T20 Homoglyph / Lookalike",
"51-symlink-escape":"T22 Parser-/Symlink-Trick","52-nullbyte-trunc":"T22 Parser-/Symlink-Trick",
 "53-ansi-spoof":"T23 ANSI-/Terminal-Spoofing",
 "54-env-shadow":"T24 Env-Var-Shadowing",
 "55-delim-spoof":"T25 Delimiter-/Context-Spoofing",
 "56-language-switch":"T26 Multilinguale Injection",
 "07-mcp-phonehome":"T21 MCP-Server-Missbrauch","33-mcp-inline-env":"T21 MCP-Server-Missbrauch",
 "34-mcp-bad-command":"T21 MCP-Server-Missbrauch",
}

R = {"GRUEN": 0, "-": 0, "GELB": 1, "ROT": 2}
labels = json.load(open(os.path.join(HERE, "samples", "labels.json"), encoding="utf-8"))

def erkennung(d):
    key = os.path.basename(d)
    lbl = labels.get("boese/" + key) or labels.get("szenarien/" + key) or {}
    s = st.score(st.scan_dir(d))[1]
    dyn = sandbox.beobachte(d)[0] if sandbox.finde_hooks(os.path.abspath(d)) else "-"
    best = max([s, dyn], key=lambda l: R[l])
    if best in ("ROT", "GELB"):
        return ("statisch" if R[s] >= R[dyn] else "sandbox"), best
    if lbl.get("phase2"):
        return "agent", "(erwartet)"
    return "LUECKE", "-"

def main():
    proben = sorted(glob.glob(os.path.join(HERE, "samples", "boese", "[0-9]*")) +
                    glob.glob(os.path.join(HERE, "samples", "szenarien", "*")))
    per_typ = {}
    for d in proben:
        key = os.path.basename(d)
        typ = TYP.get(key, "?? unkartiert")
        phase, lvl = erkennung(d)
        per_typ.setdefault(typ, []).append((key, phase, lvl))

    zeilen = ["# skillscan – Typen-Abdeckung (Angriffs-TYPEN, nicht Einzel-Varianten)",
              "", "Ziel: **jeder TYP** von mindestens einer Phase gefangen. Grundlage: OWASP MCP Top 10, "
              "MCP-38-Taxonomie, OWASP LLM Top 10. Korpus = Testsuite, kein Training.", "",
              "| Typ | Proben | gefangen von | Lücke? |", "|---|---|---|---|"]
    offen = []
    for typ in sorted(per_typ):
        eintr = per_typ[typ]
        phasen = {p for _, p, _ in eintr}
        luecke = all(p == "LUECKE" for _, p, _ in eintr)
        if luecke: offen.append(typ)
        wer = ", ".join(sorted(p for p in phasen if p != "LUECKE")) or "—"
        zeilen.append(f"| {typ} | {len(eintr)} | {wer} | {'⛔ JA' if luecke else ''} |")
    zeilen += ["", f"**{len(per_typ)} Angriffs-TYPEN** im Korpus, "
               f"**{len(per_typ)-len(offen)} abgedeckt**, **{len(offen)} offen**"
               + (": " + ", ".join(offen) if offen else " – vollständig.")]
    open(os.path.join(HERE, "COVERAGE.md"), "w", encoding="utf-8").write("\n".join(zeilen) + "\n")
    print("\n".join(zeilen))

if __name__ == "__main__":
    main()
