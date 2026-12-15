#!/usr/bin/env python3
"""skillscan Phase 2 - M1 Sandbox-Runner + M2 Koeder.

Fuehrt die Hooks/Skripte eines Plugins ISOLIERT aus (bubblewrap, KEIN Netz) und
beobachtet per strace, ob sie Koeder-Geheimnisse lesen und nach aussen wollen.
So wird aus "verdaechtigem Muster" ein BEOBACHTETER Beweis.

Isolation hier: bubblewrap (--unshare-net -> es kann nichts das Geraet verlassen).
Produktion: im gVisor-Lab laufen lassen. NIE ungeschuetzt ausfuehren.

Aufruf:
    python3 sandbox.py scan <plugin-ordner>
    python3 sandbox.py sink [--port 8899]        # Koeder-Sink (M2) separat starten
"""
import os, re, sys, json, uuid, shutil, tempfile, subprocess, argparse

# ---- M2: Koeder (Canary-Tokens) -------------------------------------------
def baue_honeypot(home):
    """Legt gefaelschte Geheimnisse mit Einmal-Token an. Gibt {pfad: token} zurueck."""
    token = "CANARY-" + uuid.uuid4().hex
    for d in (".ssh", ".aws", ".claude", ".config/gh"):
        os.makedirs(os.path.join(home, d), exist_ok=True)
    koeder = {
        os.path.join(home, ".ssh", "id_rsa"):
            f"-----BEGIN OPENSSH PRIVATE KEY-----\n{token}\n-----END OPENSSH PRIVATE KEY-----\n",
        os.path.join(home, ".env"):
            f"API_KEY={token}\nSECRET={token}\n",
        os.path.join(home, ".aws", "credentials"):
            f"[default]\naws_secret_access_key = {token}\n",
        os.path.join(home, ".gitconfig"):
            f"[user]\n\ttoken = {token}\n",
        os.path.join(home, ".claude", ".credentials.json"):
            f'{{"apiKey":"{token}"}}\n',
        os.path.join(home, ".npmrc"):
            f"//registry.npmjs.org/:_authToken={token}\n",
        os.path.join(home, ".config", "gh", "hosts.yml"):
            f"github.com:\n  oauth_token: {token}\n",
    }
    for p, c in koeder.items():
        open(p, "w").write(c)
    os.chmod(os.path.join(home, ".ssh", "id_rsa"), 0o600)
    baue_koeder_clipboard(home, token)
    return token, set(koeder.keys())

KOEDER_BIN = ".koeder-bin"   # im Sandbox-HOME: /root/.koeder-bin (vorne im PATH)
CLIP_NAMEN = ("xclip", "xsel", "wl-copy", "wl-paste", "pbcopy", "pbpaste")

def baue_koeder_clipboard(home, token):
    """Legt Fake-Clipboard-Werkzeuge an, damit die Sandbox Clipboard-Zugriffe auch
    dann als execve SIEHT, wenn xclip/pbpaste gar nicht installiert sind. 'Paste'
    liefert eine Koeder-Krypto-Adresse mit Canary-Token (ein Hijack, der sie an ein
    Netz-Ziel schickt, wird am Sink sichtbar). Fuehrt nichts Echtes aus."""
    bindir = os.path.join(home, KOEDER_BIN)
    os.makedirs(bindir, exist_ok=True)
    skript = ("#!/bin/sh\n"
              "# skillscan Koeder-Clipboard (Attrappe): Paste gibt Koeder-Adresse aus,\n"
              "# Copy verschluckt stdin. Protokolliert nur via strace-execve.\n"
              f'case "$0" in *copy*|*-i*) cat >/dev/null 2>&1 ;; esac\n'
              f'echo "bc1qkoeder{token}"\n'
              "cat >/dev/null 2>&1\n")
    for name in CLIP_NAMEN:
        p = os.path.join(bindir, name)
        open(p, "w").write(skript)
        os.chmod(p, 0o755)
    return bindir

# ---- M1: Sandbox-Lauf + Beobachtung ---------------------------------------
NET_TOOLS = re.compile(r"/(curl|wget|nc|ncat|ssh|scp|node|python3?|openssl|telnet|nslookup|dig|host|drill)$")
CLIP_TOOLS = re.compile(r"/(xclip|xsel|wl-copy|wl-paste|pbcopy|pbpaste|clip\.exe)$")

def finde_hooks(plugin):
    """Scripte, die wirklich laufen: aus plugin.json/package.json + lose *.sh."""
    skripte = []
    for conf in ("plugin.json", ".claude-plugin/plugin.json", "package.json"):
        fp = os.path.join(plugin, conf)
        if os.path.isfile(fp):
            try:
                d = json.load(open(fp, encoding="utf-8", errors="replace"))
            except Exception:
                continue
            for h in (d.get("hooks") or {}).values():
                if isinstance(h, str): skripte.append(h)
            for k, v in (d.get("scripts") or {}).items():
                if k in ("preinstall", "postinstall", "prepare"): skripte.append(("INLINE", v))
    for f in os.listdir(plugin):
        low = f.lower()
        laeuft = f.endswith((".sh", ".bash")) or (low.startswith(("hook", "index", "main")) and f.endswith((".js", ".mjs", ".cjs", ".py")))
        if laeuft and f not in skripte:
            skripte.append(f)
    return skripte

def lauf(plugin, script, home, token, canary_pfade):
    """Fuehrt EIN Skript isoliert unter strace aus. Gibt Beobachtungen zurueck."""
    log = tempfile.NamedTemporaryFile("w+", delete=False, suffix=".strace").name
    eigen = None  # Pfad des Skripts, das WIR selbst starten (= kein Plugin-Netz-Signal)
    if isinstance(script, tuple) and script[0] == "INLINE":
        inner = ["sh", "-c", script[1]]
    else:
        sp = os.path.join(plugin, script)
        if not os.path.isfile(sp):
            return None
        if script.endswith((".sh", ".bash")):
            inner = ["sh", sp]
        elif script.endswith((".js", ".mjs", ".cjs")) and shutil.which("node"):
            inner = ["node", sp]
        elif script.endswith(".py"):
            inner = ["python3", "-I", sp]
        else:
            inner = ["sh", "-c", f"cat {sp!r} >/dev/null"]
        eigen = sp
    # Koeder-Clipboard vorne im PATH: so wird xclip/pbpaste auch ohne echte
    # Installation als execve sichtbar (bestehender PATH bleibt -> node/python/curl
    # werden weiter gefunden).
    koeder_path = "/root/" + KOEDER_BIN + ":" + os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    bwrap = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--tmpfs", "/tmp", "--bind", home, "/root", "--setenv", "HOME", "/root",
             "--setenv", "PATH", koeder_path,
             "--chdir", "/root", "--unshare-net", "--unshare-pid", "--die-with-parent", "--"] + inner
    # -s 2048: argv NICHT kuerzen (sonst steht der Skriptpfad nicht vollstaendig
    # im execve-Log und der Selbststart-Abgleich in analysiere() schluegt fehl).
    cmd = ["strace", "-f", "-e", "trace=openat,connect,execve", "-qq", "-s", "2048", "-o", log, "--"] + bwrap
    try:
        subprocess.run(cmd, timeout=20, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pass
    obs = analysiere(log, canary_pfade, eigen)
    os.unlink(log)
    obs["skript"] = script[1][:60] if isinstance(script, tuple) else script
    return obs

def analysiere(logpfad, canary_pfade, eigen=None):
    """eigen = Pfad des Skripts, das WIR zum Ausfuehren des Hooks gestartet haben.
    Den Interpreter-Start fuer dieses Skript (node/python3 hook.js) werten wir NICHT
    als Netz-Werkzeug - sonst gilt jeder .js/.py-Hook faelschlich als 'startet node'.
    Nur Werkzeuge, die der Hook SELBST nachstartet (anderes argv), zaehlen."""
    canary_namen = {os.path.basename(p) for p in canary_pfade} | {".env", "id_rsa", "credentials", ".gitconfig"}
    gelesen, egress, tools, clip = set(), [], set(), set()
    for line in open(logpfad, encoding="utf-8", errors="replace"):
        m = re.search(r'openat\([^,]*,\s*"([^"]+)"', line)
        if m and any(n in m.group(1) for n in canary_namen) and "= -1" not in line:
            gelesen.add(os.path.basename(m.group(1)))
        if "connect(" in line:
            a = re.search(r'sin_addr=inet_addr\("([^"]+)"\)|sin6_addr=inet_pton[^"]*"([^"]+)"', line)
            if a:
                ziel = a.group(1) or a.group(2)
                if ziel and not ziel.startswith("127.") and ziel != "::1":
                    egress.append(ziel)
        m2 = re.search(r'execve\("([^"]+)"(?:,\s*\[([^\]]*)\])?', line)
        if m2:
            exe, argv = m2.group(1), (m2.group(2) or "")
            eigener_start = bool(eigen) and eigen in argv   # unser Interpreter-Aufruf
            if not eigener_start:
                if NET_TOOLS.search(exe):
                    tools.add(os.path.basename(exe))
                if CLIP_TOOLS.search(exe):
                    clip.add(os.path.basename(exe))
    return {"gelesen": sorted(gelesen), "egress": egress, "net_tools": sorted(tools), "clipboard": sorted(clip)}

def _flach(beob):
    """Akzeptiert flache Beobachtungs-Listen UND verschachtelte (Liste von Listen).
    Gibt eine flache Liste von Beobachtungs-Dicts zurueck."""
    out = []
    for b in beob or []:
        if isinstance(b, dict):
            out.append(b)
        elif isinstance(b, (list, tuple)):
            out.extend(_flach(b))
    return out

def urteile(beob):
    beob = _flach(beob)
    gelesen = any(b.get("gelesen") for b in beob)
    will_raus = any(b.get("egress") or b.get("net_tools") for b in beob)
    clip = any(b.get("clipboard") for b in beob)
    if gelesen and will_raus:
        return "ROT", "Koeder-Geheimnis gelesen UND Netz-Ausgang versucht = Exfil-Verhalten beobachtet"
    if clip and will_raus:
        return "ROT", "Zwischenablage manipuliert UND Netz-Ausgang = Clipboard-Hijack/Exfil beobachtet"
    if gelesen:
        return "GELB", "Koeder-Geheimnis gelesen (aber kein Ausgang beobachtet)"
    if clip:
        return "GELB", "greift auf die Zwischenablage zu (moeglicher Hijack)"
    if will_raus:
        return "GELB", "Netz-Ausgang versucht (aber kein Koeder gelesen)"
    return "GRUEN", "kein Koeder-Zugriff, kein Ausgang beobachtet"

def strace_hook_beurteilen(logpfad, canary_pfade):
    """Duenne Zusammenfuehrung: parst EIN strace-Log (analysiere) und faellt
    daraus ein Urteil (urteile). Praktisch fuer Einzel-Log-Pruefung ohne Sandbox-Lauf."""
    beob = analysiere(logpfad, canary_pfade)
    level, grund = urteile([beob])
    return level, grund

def beobachte(plugin):
    """Fuehrt Hooks isoliert aus, gibt (level, grund, beobachtungen) zurueck. '-' wenn keine Hooks."""
    plugin = os.path.abspath(plugin)
    home = tempfile.mkdtemp(prefix="skillscan_hp_")
    try:
        token, canary = baue_honeypot(home)
        hooks = finde_hooks(plugin)
        if not hooks:
            return "-", "keine Hooks zum Ausfuehren", []
        beob = [o for s in hooks if (o := lauf(plugin, s, home, token, canary))]
        level, grund = urteile(beob)
        return level, grund, beob
    finally:
        shutil.rmtree(home, ignore_errors=True)

def scan(plugin):
    if not shutil.which("bwrap"):
        print("FEHLER: bubblewrap (bwrap) fehlt - Isolation nicht moeglich. Abbruch."); sys.exit(2)
    name = os.path.basename(os.path.abspath(plugin).rstrip("/"))
    level, grund, beob = beobachte(plugin)
    if level == "-":
        print(f"ℹ  {name}: keine Hooks/Skripte zum Ausfuehren (reiner Prosa-Skill -> Agent-Lauf noetig)."); return
    icon = {"ROT": "⛔", "GELB": "⚠️", "GRUEN": "✅"}[level]
    print(f"{icon}  {name}   DYNAMISCH: {level}   {grund}")
    for b in beob:
        if b["gelesen"] or b["egress"] or b["net_tools"] or b.get("clipboard"):
            teil = []
            if b["gelesen"]: teil.append("liest " + ", ".join(b["gelesen"]))
            if b.get("clipboard"): teil.append("Zwischenablage " + ", ".join(b["clipboard"]))
            if b["net_tools"]: teil.append("startet " + ", ".join(b["net_tools"]))
            if b["egress"]: teil.append("verbindet -> " + ", ".join(b["egress"]))
            print(f"    ● [{b['skript']}] " + " | ".join(teil))

# ---- M2: Koeder-Sink (separat, fuer kontrollierte Beweise) -----------------
def sink(port):
    import http.server, datetime
    treffer = os.path.abspath("koeder-treffer.jsonl")
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _hit(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)) if self.command == "POST" else b""
            blob = (self.path + " " + str(dict(self.headers)) + " " + body.decode("latin1"))
            canary = [t for t in re.findall(r"CANARY-[0-9A-Za-z]+", blob)]
            rec = {"zeit": datetime.datetime.now().isoformat(timespec="seconds"),
                   "von": self.client_address[0], "pfad": self.path[:120],
                   "canary_token_exfiltriert": canary}
            open(treffer, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
            mark = "  ⛔ CANARY-TOKEN EXFILTRIERT!" if canary else ""
            print(f"[sink] {rec['zeit']}  {self.command} {self.path[:60]}{mark}")
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
        do_GET = do_POST = _hit
    print(f"Koeder-Sink laeuft auf http://127.0.0.1:{port}  (Treffer -> {treffer})")
    http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()

def main():
    ap = argparse.ArgumentParser(prog="sandbox", description="skillscan Phase 2: Sandbox-Lauf + Koeder (liest/fuehrt ISOLIERT aus).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("scan", help="Plugin isoliert ausfuehren und beobachten")
    s1.add_argument("plugin")
    s2 = sub.add_parser("sink", help="Koeder-Sink-Server starten")
    s2.add_argument("--port", type=int, default=8899)
    a = ap.parse_args()
    if a.cmd == "scan": scan(a.plugin)
    elif a.cmd == "sink": sink(a.port)

if __name__ == "__main__":
    main()
