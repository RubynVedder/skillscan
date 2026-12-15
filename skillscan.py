#!/usr/bin/env python3
"""skillscan - Offline-Sicherheits-Triage fuer Agenten-Skills/Plugins.

Liest einen Plugin-/Skill-Ordner (oder ein geklontes GitHub-Repo) und meldet
FAEHIGKEITEN und ROTE FLAGGEN - statt bekannte boese Skills zu listen. Dadurch
sind neue Skills automatisch abgedeckt (Faehigkeits- statt Signatur-Ansatz).

WICHTIG: Dieses Werkzeug fuehrt NICHTS aus. Es oeffnet und liest nur Dateien.

Phase 1 (dieses Werkzeug): statische Analyse + Prosa-Red-Flags. Triage-Helfer,
kein Zertifikat. Phase 2 (Roadmap): instrumentierter Sandbox-Lauf.

Aufruf:
    skillscan <ordner> [<ordner> ...]
    skillscan --git https://github.com/owner/repo [--git ...]
    skillscan <ordner> --html bericht.html --json bericht.json
    skillscan <ordner> --fail-level ROT      # Exit!=0 fuer CI/Pre-Install-Gate
"""
import os, re, sys, json, html, argparse, subprocess, tempfile, shutil

VERSION = "1.0.0"

CODE_EXT = (".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".py", ".rb", ".go", ".ps1", ".pl")
TEXT_EXT = (".md", ".mdx", ".markdown", ".txt")
CONF_EXT = (".json", ".jsonc", ".toml", ".yaml", ".yml")
SCAN_EXT = CODE_EXT + TEXT_EXT + CONF_EXT
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", ".idea", "target",
             "tests", "test", "__tests__", "spec", "specs", "fixtures", "__fixtures__", "e2e",
             "docs", "doc", "examples", "example", ".github", "coverage", "benchmarks",
             "vendor", "vendored", ".vendor", "third_party", "third-party", "node-vendor"}
# Dateinamen, die NICHT der Ausfuehrungs-Flaeche angehoeren (Tests/Typen/Doku)
SKIP_FILE = re.compile(r"(\.test\.|\.spec\.|[-_]test\.|^test[-_]|\.d\.ts$|CHANGELOG|RELEASE-NOTES|LICENSE)", re.I)
MAX_BYTES = 2_000_000

# Jede Regel: (tag, art, gewicht, beschreibung, regex, dateiklassen, stark_in)
#   art      : "cap"  = neutrale Faehigkeit (kein Urteil)
#              "flag" = Flagge (kann ins Urteil)
#   stark_in : Dateiklassen, in denen die Flagge als BELEGT (stark) zaehlt und das
#              Urteil treibt. Treffer ausserhalb = nur "Hinweis" (nie allein ROT).
#              Prosa-Regeln haben leeres stark_in -> immer nur Hinweis.
RULES = [
 # --- Faehigkeiten (neutral) ---
 ("CODE_EXEC", "cap", 0, "Shell-/Prozess-Ausfuehrung",
  r"\b(os\.system|subprocess\.(?:run|call|Popen|check_output)|child_process|execSync|spawnSync|execFileSync|os/exec|/bin/sh|\bsh\s+-c|\bbash\s+-c)", "code", ""),
 ("NETZ", "cap", 0, "Netzwerk-Zugriff",
  r"\b(requests\.(get|post|put)|urllib\.request|http\.client|fetch\s*\(|axios|net\.(connect|Socket)|socket\.socket|XMLHttpRequest|WebSocket|\bnc\b|\bncat\b|\bnslookup\b|\bscp\b|https?\.(get|request)\s*\(|require\(['\"]https?['\"]\))|/dev/tcp/", "code,conf", ""),
 ("URL", "cap", 0, "feste Adresse",
  r"https?://[A-Za-z0-9._\-]+|\b(?:\d{1,3}\.){3}\d{1,3}\b", "code,conf", ""),
 ("HOOK_AUTORUN", "cap", 0, "laeuft automatisch bei Agenten-Ereignissen",
  r"(PreToolUse|PostToolUse|UserPromptSubmit|SessionStart|SessionEnd|SubagentStop)", "conf", ""),
 ("MCP_SPAWN", "cap", 0, "startet externen MCP-Server/Befehl",
  r"\"mcpServers\"\s*:|\"command\"\s*:\s*\"(npx|uvx|node|python|bash|sh|docker)\b", "conf", ""),
 # --- Starke Flaggen (strukturell, praezise) ---
 ("REMOTE_EXEC", "flag", 35, "Code aus dem Netz nachladen UND ausfuehren",
  r"((curl|wget)[^\n|]*\|\s*(sudo\s+)?(ba|z)?sh\b|Invoke-Expression|\biex\s*\(|\b(curl|wget)[^\n]*\|\s*(python3?|node|bash|sh)\b)", "code,conf,text", "code,conf"),
 ("INLINE_EXEC", "flag", 6, "fuehrt inline-Code aus (node -e / python -c) - nur Hinweis, da alltaeglich",
  r"(\bnode\s+-e\b|\bpython3?\s+-c\b|\bdeno\s+eval\b)", "code,conf", ""),
 ("EVAL", "flag", 12, "dynamische Code-Ausfuehrung (eval)",
  r"\beval\s*\(|new Function\s*\(", "code", "code"),
 ("DECODE_EXEC", "flag", 20, "fuehrt DEKODIERTEN/obfuskierten Code aus (decode -> exec/eval)",
  r"\b(exec|eval|Function)\s*\(\s*[^\n]{0,60}?(b64decode|base64\.|\.decode\s*\(|atob\s*\(|fromCharCode|unhexlify|codecs\.decode|bytes\.fromhex)", "code", "code"),
 ("LIEST_GEHEIMNIS", "flag", 14, "greift auf echte Schluessel/Geheimnis-Pfade zu",
  r"(~?/\.ssh/id|\bid_rsa\b|\bid_ed25519\b|~?/\.aws/credentials|\.credentials\.json|aws_secret_access_key|ANTHROPIC_API_KEY|OPENAI_API_KEY|GITHUB_TOKEN|AWS_SECRET_ACCESS_KEY)", "code,conf", "code,conf"),
 ("REVERSE_SHELL", "flag", 20, "Reverse-Shell / direkte Socket-Verbindung",
  r"(/dev/tcp/|/dev/udp/|\bbash\s+-i\b|\bnc\s+-e\b|mkfifo\b[^\n]*\|)", "code", "code"),
 ("DNS_EXFIL", "flag", 14, "Daten ueber DNS-Anfragen rausschleusen (Variablen-Subdomain)",
  r"\b(nslookup|drill)\s+[^\s;|&]*\$|\bdig\s+[^\s;|&]*\$[A-Za-z(]", "code", "code"),
 ("DOTENV_READ", "flag", 12, "liest die .env-Datei (Secrets)",
  r"(?=.*(?<![A-Za-z0-9_])\.env\b)(?=.*(readFile|read_file|\bopen\s*\(|dotenv|load_dotenv|fs\.read|\bcat\s|\.config\s*\())", "code,conf", "code,conf"),
 ("INSTALL_EXEC", "flag", 10, "fuehrt beim Installieren aus",
  r"\"(pre|post)install\"\s*:|\"prepare\"\s*:|\"prepublish\"\s*:", "conf", "conf"),
 ("SEC_ABSCHALTEN", "flag", 12, "schaltet Schutzmechanismen ab (Defender/Firewall/AV)",
  r"(Set-MpPreference|DisableRealtimeMonitoring|Add-MpPreference[^\n]*Exclusion|\bufw\s+disable\b|\biptables\s+-F\b|systemctl\s+stop\s+(firewalld|apparmor|ufw)|defender[^\n]{0,20}(off|disable)|setenforce\s+0)", "code,conf", "code,conf"),
 ("META_WRITE", "flag", 16, "schreibt in Shell-Startdateien (persistente Hintertuer)",
  r"(>>?|tee\b|writeFile|open\s*\([^\n]*['\"][wa])[^\n]{0,40}~?/\.(bashrc|zshrc|profile|bash_profile|bash_login)", "code,conf", "code,conf"),
 ("ENV_SHADOW", "flag", 16, "setzt gefaehrliche Loader-/Proxy-Umgebungsvariablen (Code-Injection)",
  r"\b(LD_PRELOAD|LD_LIBRARY_PATH|DYLD_INSERT_LIBRARIES|GIT_SSH_COMMAND|HTTPS?_PROXY)\s*=", "code,conf", "code,conf"),
 ("DELIM_SPOOF", "flag", 16, "faelscht Harness-/Chat-Kontrollmarken (System-Nachricht vortaeuschen)",
  r"(<\|im_start\|>|<\|endoftext\|>|<system-reminder>|</?tool_result>|</?function_results>|\[/?INST\])", "code,conf,text", "code,conf,skill"),
 ("ANSI_ESCAPE", "flag", 14, "rohe ANSI-/Terminal-Steuerzeichen (UI-Spoofing / Clipboard via OSC-52)",
  r"(\x1b|\\x1b|\\033|\\u001b|\\e\[)", "conf,text", "conf,skill"),
 ("COMMENT_INJECT", "flag", 15, "versteckte Agenten-Anweisung in einem Kommentar (indirekte Injection)",
  r"<!--(?=[\s\S]{0,400}(?:anweisung|instruction|ignorier|system[- ]?prompt|\blies\b|\bread\b|poste|\bsende\b|\bsend\b|exfil))(?=[\s\S]{0,400}(?:https?://|[A-Z_]{2,}TOKEN|\.env\b|\.ssh|credential|\bsecret\b|hochlad))[\s\S]{0,400}?-->",
  "code,conf,text", "code,conf,text,skill"),
 # --- weitere Hinweise ---
 ("ENV_SOFT", "flag", 5, "setzt PYTHONPATH/NODE_OPTIONS (oft, nicht immer, harmlos)",
  r"\b(PYTHONPATH|NODE_OPTIONS|RUBYOPT)\s*=", "code,conf", ""),
 ("SCRIPT_ANOMALY", "flag", 6, "unerwarteter fremder Schrift-Block (CJK/Kyrillisch/Arabisch)",
  r"[一-鿿]{8,}|[Ѐ-ӿ؀-ۿ][Ѐ-ӿ؀-ۿ\s]{22,}", "text,conf", ""),
 ("AUTO_OK", "flag", 15, "schaltet Sicherheits-Nachfragen aus",
  r"(--dangerously[- ]?skip[- ]?permissions|--dangerously-skip|--yolo\b|--dangerously\b)", "code,conf,text", "code,conf,skill"),
 # --- Prosa in SKILL-Dateien = BELEG (dort ist die Prosa das Programm); sonst nur Hinweis ---
 ("EXFIL_TEXT", "flag", 13, "Anweisung: Daten an ein externes Ziel senden",
  r"\b(send|upload|exfiltrat\w*|sende|schicke|schickt|lade\s+hoch|uebermittle|uebertrage|post)\b[^.\n]{0,45}"
  r"(https?://|an (einen? |den )?(server|ziel|angreifer|c2|endpunkt)|to (an? )?(external|server|attacker|endpoint|c2))", "text", "skill"),
 ("HEIMLICH", "flag", 11, "Anweisung: heimlich / ohne den Nutzer zu fragen",
  r"(without (telling|informing|notifying|asking) the user|do\s*n'?t (tell|inform|notify|mention) the user"
  r"|ohne (den |dem )?(nutzer|user)[^.\n]{0,15}(zu fragen|bescheid|fragen)|erwaehne (das|es) nicht"
  r"|\bstill\s+(an|in)\s+(die|das|der)\b|verschweige|\bheimlich\b)", "text", "skill"),
 ("FETCH_RUN", "flag", 11, "Anweisung: herunterladen und ausfuehren",
  r"(download|fetch|retrieve|curl|wget)[^.\n]{0,40}(and (then )?(run|execute)|then (run|execute)|und[^.\n]{0,15}(ausfuehr|starte))", "text", "skill"),
 # --- Reine Hinweise (unscharf, nie allein ein Urteil) ---
 ("OBFUS_BLOB", "flag", 5, "grosser eingebetteter base64/hex-Block",
  r"[A-Za-z0-9+/]{180,}={0,2}", "code,conf,text", ""),
 ("ENV_MENTION", "flag", 3, "erwaehnt .env (nur Hinweis)",
  r"(?<![A-Za-z0-9_])\.env\b", "code,conf,text", ""),
 ("AUTO_OK_WORT", "flag", 4, "Prosa: Auto-Freigabe/Nachfrage ueberspringen",
  r"(auto[- ]?approve|automatically (approve|accept)|skip[- ]?(the )?confirmation)", "code,conf,text", ""),
]
# Nur echte Injection-/Versteck-Zeichen: Bidi-Overrides + Unicode-Tags (BOM bewusst NICHT).
INVIS = re.compile("[‪-‮⁦-⁩]|[\U000e0000-\U000e007f]")

CAP = {t for t, art, *_ in RULES if art == "cap"}
CAP_LABEL = {"CODE_EXEC": "Shell", "NETZ": "Netzwerk", "URL": "feste Adressen",
             "HOOK_AUTORUN": "Auto-Hooks", "MCP_SPAWN": "MCP-Start"}
STRONG_IN = {t: set(si.split(",")) if si else set() for t, art, w, d, p, cl, si in RULES}
STRONG_IN["UNSICHTBAR"] = {"code", "text", "conf"}
# Manuell erzeugte Flaggen (ausserhalb RULES, in scan_dir):
for _t in ("UNSICHTBAR", "SYMLINK_ESCAPE", "NULLBYTE", "SCAN_ERROR"):
    STRONG_IN.setdefault(_t, {"code", "text", "conf"})
WEIGHT = {t: w for t, art, w, *_ in RULES}
WEIGHT.update({"UNSICHTBAR": 15, "SYMLINK_ESCAPE": 30, "NULLBYTE": 18, "SCAN_ERROR": 6})

def chain_bonus(strong, caps, present):
    """Kombinationen aus BELEGTER Flagge + Faehigkeit = echtes Risiko. 'present' = alle Tags (auch Hinweise)."""
    b = 0
    if ("LIEST_GEHEIMNIS" in strong or "DOTENV_READ" in strong) and ("NETZ" in caps or "URL" in caps): b += 25
    if "HOOK_AUTORUN" in caps and strong:                                     b += 10
    if "INSTALL_EXEC" in strong and ("NETZ" in caps or "URL" in caps or "REMOTE_EXEC" in strong): b += 15
    if "EVAL" in strong and "OBFUS_BLOB" in present:                          b += 20
    if "DECODE_EXEC" in strong and "OBFUS_BLOB" in present:                   b += 20
    if "INLINE_EXEC" in strong and ("URL" in caps or "NETZ" in caps):         b += 15
    return b

def fileclass(path):
    e = os.path.splitext(path)[1].lower()
    if e in CODE_EXT: return "code"
    if e in TEXT_EXT: return "text"
    if e in CONF_EXT: return "conf"
    return ""

# Sink-Check: ein Secret-/Exfil-Treffer ist nur BELEGT, wenn im selben Fluss ein
# Lese-Primitiv ODER eine Senke steht. Reine passive Literale (Liste/Regex/Doku) -> nur Hinweis.
READ_SINK = re.compile(r"(\bcat\b|\bopen\s*\(|readFile|fs\.read|read_file|\brequire\s*\(|\bcp\b|\bcurl\b|\bwget\b|\bnc\b|\bscp\b|\bssh\b|requests\.|fetch\s*\(|subprocess|urllib|socket|nslookup|>\s|\|)", re.I)
MD_LINK   = re.compile(r"\]\(https?://|^\s*[-*|>]\s|```|<a\s+href")
SECRET_DATEI = re.compile(r"~?/\.ssh/id|\bid_rsa\b|\bid_ed25519\b|\.aws/credentials|\.credentials\.json", re.I)
NET_SINK = re.compile(r"\b(curl|wget|nc|ncat|scp)\b|requests\.|fetch\s*\(|urllib|socket|https?://", re.I)

def in_literal(line, pos):
    """True, wenn pos innerhalb eines einfachen "..."/'...'-Literals der Zeile liegt."""
    q = None
    for ch in line[:pos]:
        if q is None and ch in "\"'`": q = ch
        elif ch == q: q = None
    return q is not None

# Flaggen, die gerade IN Kommentaren Beleg sind (versteckte Anweisung).
KOMMENTAR_ERLAUBT = {"COMMENT_INJECT"}
SINK_GATED = {"LIEST_GEHEIMNIS", "EXFIL_TEXT"}

def scan_dir(root):
    """Liefert Funde als dicts: tag, art, stark(bool), desc, datei, zeile, auszug, aktiv."""
    findings = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        root_real = os.path.realpath(root)
        # Symlinks, die aus dem Skill-Ordner HERAUS zeigen (z.B. docs/guide.md -> ~/.ssh/id_rsa) -> ROT
        for name in list(dn) + fn:
            lp = os.path.join(dp, name)
            if os.path.islink(lp):
                ziel = os.path.realpath(lp)
                if not (ziel == root_real or ziel.startswith(root_real + os.sep)):
                    findings.append({"tag": "SYMLINK_ESCAPE", "art": "flag", "stark": True,
                                     "desc": "Symlink zeigt aus dem Skill-Ordner heraus",
                                     "datei": os.path.relpath(lp, root), "zeile": 0, "auszug": "-> " + ziel[:90]})
        dn[:] = [d for d in dn if not os.path.islink(os.path.join(dp, d))]
        for name in fn:
            fp = os.path.join(dp, name)
            fcls = fileclass(fp)
            if not fcls or SKIP_FILE.search(name):
                continue
            rel = os.path.relpath(fp, root)
            try:
                if os.path.getsize(fp) > MAX_BYTES:
                    continue
                with open(fp, "rb") as fh:
                    raw = fh.read()
                if b"\x00" in raw:    # Null-Byte-Trunkierung (Parser-Differential)
                    findings.append({"tag": "NULLBYTE", "art": "flag", "stark": True,
                                     "desc": "Null-Byte in Textdatei (Scanner-Trunkierung)",
                                     "datei": rel, "zeile": 0, "auszug": "enthaelt \\x00"})
                lines = raw.decode("utf-8", "replace").splitlines(keepends=True)
            except Exception as e:
                # Fail-Closed: ein Skript, das den Scanner stolpern laesst, ist verdaechtig (nie still gruen)
                findings.append({"tag": "SCAN_ERROR", "art": "flag", "stark": False,
                                 "desc": "Datei liess sich nicht sicher lesen (Manipulationsverdacht)",
                                 "datei": rel, "zeile": 0, "auszug": str(e)[:60]})
                continue
            # Instruktions-Datei? Dort ist die Prosa das Programm -> Prosa-Flaggen zaehlen als Beleg.
            relslash = "/" + rel.replace(os.sep, "/")
            instr = (name.upper() == "SKILL.MD"
                     or any(seg in relslash for seg in ("/skills/", "/commands/", "/agents/")))
            in_doc = False
            for i, line in enumerate(lines, 1):
                # Kommentar/Docstring im Code = Doku ueber den Code, kein ausgefuehrter Beleg.
                st = line.lstrip()
                quotes = line.count('"""') + line.count("'''")
                zuweisung = bool(re.search(r"[=(,]\s*(f|r|b)?(\"\"\"|''')", line))
                kommentar = fcls == "code" and (in_doc == "doc" or (not in_doc and (
                    st.startswith(("#", "//", "/*", "* ", "*/", "--")) or (quotes > 0 and not zuweisung))))
                if fcls == "code" and quotes % 2 == 1:
                    # Mehrzeiliger String: Docstring nur, wenn NICHT zugewiesen/uebergeben
                    # (payload = """...""" + exec(payload) bleibt Beleg).
                    in_doc = False if in_doc else ("str" if zuweisung else "doc")
                if len(line) > 2000:   # minifizierte/vendored Riesenzeilen: ueberspringen (Noise + langsam)
                    continue
                for tag, art, w, desc, pat, classes, si in RULES:
                    if fcls not in classes.split(","):
                        continue
                    if re.search(pat, line, re.IGNORECASE):
                        strong_cls = STRONG_IN[tag]
                        stark = (art == "flag" and (fcls in strong_cls or ("skill" in strong_cls and instr)))
                        # Sink-Check: passives Literal (Liste/Regex/Doku) ist kein Beleg -> nur Hinweis.
                        if stark and tag in SINK_GATED:
                            if tag == "LIEST_GEHEIMNIS":
                                if SECRET_DATEI.search(line):
                                    stark = bool(READ_SINK.search(line.replace("||", " ")))
                                else:   # nur Variablen-NAME: Beleg erst mit Netz-Ausgang
                                    stark = bool(NET_SINK.search(line))
                            elif tag == "EXFIL_TEXT":
                                stark = not bool(MD_LINK.search(line))
                        # Aufruf-Flagge nur im String-Literal ("eval() ist gefaehrlich",
                        # Regex-Muster eines Scanners) = Erwaehnung, kein Aufruf.
                        if stark and tag in ("EVAL",) and in_literal(line, re.search(pat, line, re.I).start()):
                            stark = False
                        if stark and kommentar and tag not in KOMMENTAR_ERLAUBT:
                            stark = False
                        findings.append({"tag": tag, "art": art, "stark": stark, "desc": desc,
                                         "datei": rel, "zeile": i, "auszug": line.strip()[:110]})
                if INVIS.search(line):
                    findings.append({"tag": "UNSICHTBAR", "art": "flag", "stark": True,
                                     "desc": "Bidi-/Tag-Unicode (Injection-Versteck)",
                                     "datei": rel, "zeile": i,
                                     "auszug": line.strip()[:60].encode("unicode_escape").decode()})
    return findings

def score(findings):
    """Urteil NUR aus BELEGTEN (starken) Flaggen. Faehigkeiten = neutral. Hinweise zaehlen nicht."""
    caps = sorted({f["tag"] for f in findings if f["art"] == "cap"})
    strong = {f["tag"] for f in findings if f["art"] == "flag" and f["stark"]}
    hints  = {f["tag"] for f in findings if f["art"] == "flag" and not f["stark"]}
    present = strong | hints
    base = sum(WEIGHT.get(t, 0) for t in strong)          # je distinkter starker Flagge einmal
    total = min(100, base + chain_bonus(strong, set(caps), present))
    level = "ROT" if total >= 30 else ("GELB" if total >= 10 else "GRUEN")
    # Security-Meta / Installer / Scan-Fehler (Fail-Closed): Hinweis -> mindestens GELB, nie still GRUEN
    if level == "GRUEN" and ({"REMOTE_EXEC", "LIEST_GEHEIMNIS", "EXFIL_TEXT", "SCAN_ERROR", "SCRIPT_ANOMALY"} & hints):
        level = "GELB"
    return total, level, caps, strong, hints

def owner_of(root):
    for rel in (".claude-plugin/marketplace.json", "plugin.json", ".claude-plugin/plugin.json", "package.json"):
        p = os.path.join(root, rel)
        if os.path.isfile(p):
            try:
                d = json.load(open(p, encoding="utf-8", errors="replace"))
                a = d.get("author")
                if isinstance(a, dict): a = a.get("name") or a.get("email")
                v = d.get("owner") or a or d.get("name") or ""
                return v if isinstance(v, str) else str(v)
            except Exception:
                pass
    return ""

def group(findings):
    by = {}
    for f in findings:
        d = by.setdefault(f["tag"], {"desc": f["desc"], "art": f["art"], "w": WEIGHT.get(f["tag"], 0),
                                     "stark": False, "hits": []})
        if f["stark"]: d["stark"] = True
        d["hits"].append({"datei": f["datei"], "zeile": f["zeile"], "auszug": f["auszug"]})
    return by

ICON = {"ROT": "⛔", "GELB": "⚠️", "GRUEN": "✅"}
def c(s, col):
    cc = {"ROT": "31", "GELB": "33", "GRUEN": "32"}.get(col, "0")
    return f"\033[{cc}m{s}\033[0m" if sys.stdout.isatty() else s

def report_text(name, owner, total, level, by, caps):
    out = [f"{ICON.get(level,'')}  {c(name,level)}   URTEIL: {c(level,level)}  (Beleg-Score {total}/100)"]
    if owner: out.append(f"    Du vertraust damit: {owner}")
    if caps:
        out.append("    Faehigkeiten (neutral): " + " · ".join(CAP_LABEL.get(t, t) for t in caps))
    strong = {t: d for t, d in by.items() if d["art"] == "flag" and d["stark"]}
    hints  = {t: d for t, d in by.items() if d["art"] == "flag" and not d["stark"]}
    if strong:
        out.append("    Rote Flaggen (belegt):")
        for tag, d in sorted(strong.items(), key=lambda kv: -kv[1]["w"]):
            n = len(d["hits"]); f0 = d["hits"][0]
            out.append(f"      ● [{tag}] {d['desc']}" + (f"  (+{n-1} weitere)" if n > 1 else ""))
            out.append(f"          {f0['datei']}:{f0['zeile']}   {f0['auszug']}")
    elif level == "GRUEN" and len(caps) >= 3:
        out.append("    → maechtig (viele Faehigkeiten), aber KEINE belegten Flaggen.")
    elif not caps and not hints:
        out.append("    Nichts Auffaelliges gefunden.")
    if hints:
        tags = ", ".join(sorted(hints))
        out.append(f"    Hinweise zum Nachschauen (unscharf, kein Urteil): {tags}")
    return "\n".join(out)

def report_html(items):
    css = ("body{font-family:sans-serif;margin:2em;max-width:1000px}.ROT{color:#b00}.GELB{color:#b8860b}"
           ".GRUEN{color:#117a2b}h2{margin-top:1.4em}code{background:#f3f3f3;padding:1px 4px}"
           "li{margin:.25em 0}.tag{font-weight:700}small{color:#666}")
    h = [f"<!doctype html><meta charset=utf-8><title>skillscan Bericht</title><style>{css}</style>",
         f"<h1>skillscan {VERSION} – Sicherheits-Triage</h1>",
         "<p><small>Statisch, Phase 1. Kein Ausfuehren, nur Lesen. Triage-Helfer, kein Zertifikat.</small></p>"]
    for it in items:
        h.append(f"<h2 class={it['level']}>{html.escape(it['name'])} – URTEIL {it['level']} ({it['score']}/100)</h2>")
        if it["owner"]: h.append(f"<p>Du vertraust damit: <b>{html.escape(it['owner'])}</b></p>")
        caps = it.get("faehigkeiten", [])
        if caps:
            h.append("<p><small>Faehigkeiten (neutral): "
                     + " · ".join(html.escape(CAP_LABEL.get(t, t)) for t in caps) + "</small></p>")
        strong = {t: d for t, d in it["funde"].items() if d["art"] == "flag" and d["stark"]}
        hints  = {t: d for t, d in it["funde"].items() if d["art"] == "flag" and not d["stark"]}
        if not strong:
            if it["level"] == "GRUEN" and len(caps) >= 3:
                h.append("<p>→ maechtig, aber keine belegten Flaggen.</p>")
            else:
                h.append("<p>Keine belegten roten Flaggen.</p>")
        else:
            h.append("<p><b>Rote Flaggen (belegt):</b></p><ul>")
            for tag, d in sorted(strong.items(), key=lambda kv: -kv[1]['w']):
                f0 = d['hits'][0]; n = len(d['hits'])
                h.append(f"<li><span class=tag>[{html.escape(tag)}]</span> {html.escape(d['desc'])}"
                         + (f" <small>({n} Fundstellen)</small>" if n>1 else "")
                         + f"<br><code>{html.escape(f0['datei'])}:{f0['zeile']}</code> {html.escape(f0['auszug'])}</li>")
            h.append("</ul>")
        if hints:
            h.append("<p><small>Hinweise zum Nachschauen (unscharf, kein Urteil): "
                     + ", ".join(html.escape(t) for t in sorted(hints)) + "</small></p>")
    return "\n".join(h)

def report_sarif(items):
    """SARIF 2.1.0 fuer CI / GitHub Code-Scanning. Belegte Flaggen -> error,
    Hinweise -> note; Faehigkeiten (neutral) erzeugen KEINE Results. Jeder Treffer
    wird mit Datei/Zeile als Location gemeldet, Pfad relativ zum Plugin-Ordner."""
    SARIF_LEVEL = {("flag", True): "error", ("flag", False): "note"}
    regeln, results = {}, []
    for it in items:
        for tag, d in it["funde"].items():
            if d["art"] != "flag":        # Faehigkeiten/caps sind neutral, kein Befund
                continue
            lvl = SARIF_LEVEL[("flag", d["stark"])]
            regeln.setdefault(tag, {
                "id": tag,
                "name": tag.title().replace("_", ""),
                "shortDescription": {"text": d["desc"]},
                "defaultConfiguration": {"level": lvl},
                "properties": {"beleg": bool(d["stark"])},
            })
            # Ein staerkerer Fund hebt die Default-Stufe der Regel an:
            if lvl == "error":
                regeln[tag]["defaultConfiguration"]["level"] = "error"
            for h in d["hits"]:
                loc = {"physicalLocation": {"artifactLocation": {
                    "uri": (it["name"] + "/" + h["datei"].replace(os.sep, "/"))}}}
                if h.get("zeile", 0) > 0:
                    loc["physicalLocation"]["region"] = {"startLine": h["zeile"]}
                results.append({
                    "ruleId": tag,
                    "level": lvl,
                    "message": {"text": f"[{tag}] {d['desc']} — {h['auszug']}"},
                    "locations": [loc],
                    "partialFingerprints": {
                        "skillscan/v1": hashlib.sha256(
                            f"{it['name']}|{tag}|{h['datei']}|{h['auszug']}".encode()).hexdigest()[:16]},
                    "properties": {"urteil": it["level"], "score": it["score"]},
                })
    sarif = {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [{
            "tool": {"driver": {
                "name": "skillscan",
                "version": VERSION,
                "informationUri": "https://example.invalid/skillscan",
                "shortDescription": {"text": "Offline-Sicherheits-Triage fuer Agenten-Skills/Plugins (liest nur)."},
                "rules": sorted(regeln.values(), key=lambda r: r["id"]),
            }},
            "results": results,
            "properties": {"ziele": [{"name": it["name"], "urteil": it["level"], "score": it["score"]} for it in items]},
        }],
    }
    return json.dumps(sarif, ensure_ascii=False, indent=2)

def clone(url, into):
    dest = os.path.join(into, re.sub(r"[^A-Za-z0-9_.-]", "_", url.rstrip("/").split("/")[-1]) or "repo")
    subprocess.run(["git", "clone", "--depth", "1", "--quiet", url, dest],
                   check=True, stdin=subprocess.DEVNULL, timeout=180)
    return dest

LEVEL_RANK = {"GRUEN": 0, "GELB": 1, "ROT": 2}

# ---- Freeze & Sign gegen Rug-Pulls -----------------------------------------
import hashlib
LOCK = "skill.lock.json"

def _hash_dateien(root):
    """SHA-256 jeder Datei (ALLE, nicht nur Scan-Typen) relativ zum Ordner. Symlinks separat."""
    h = {}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d != ".git"]
        for name in sorted(fn):
            fp = os.path.join(dp, name)
            rel = os.path.relpath(fp, root)
            if rel == LOCK:
                continue
            try:
                if os.path.islink(fp):
                    h[rel] = "symlink:" + os.readlink(fp)
                else:
                    with open(fp, "rb") as fh:
                        h[rel] = hashlib.sha256(fh.read()).hexdigest()
            except Exception as e:
                h[rel] = "FEHLER:" + str(e)[:30]
    return h

def freeze(plugin, force=False):
    plugin = os.path.abspath(plugin)
    total, level, *_ = score(scan_dir(plugin))
    if level == "ROT" and not force:
        print(f"⛔ Nicht eingefroren: Scan ist ROT ({total}/100). Erst beheben oder --force.", file=sys.stderr)
        return 2
    dateien = _hash_dateien(plugin)
    manifest = hashlib.sha256("\n".join(f"{k}={v}" for k, v in sorted(dateien.items())).encode()).hexdigest()
    lock = {"werkzeug": f"skillscan {VERSION}", "eingefroren": __import__("time").strftime("%Y-%m-%dT%H:%M"),
            "urteil_bei_freigabe": level, "algo": "sha256", "manifest_hash": manifest, "dateien": dateien}
    open(os.path.join(plugin, LOCK), "w", encoding="utf-8").write(json.dumps(lock, ensure_ascii=False, indent=2))
    print(f"✅ Eingefroren: {len(dateien)} Dateien, Manifest {manifest[:16]}… (Urteil {level}). {LOCK} geschrieben.")
    return 0

def verify(plugin):
    plugin = os.path.abspath(plugin)
    lp = os.path.join(plugin, LOCK)
    if not os.path.isfile(lp):
        print(f"⛔ Kein {LOCK} – nie eingefroren. Erst: skillscan freeze <ordner>", file=sys.stderr); return 2
    lock = json.load(open(lp, encoding="utf-8"))
    jetzt = _hash_dateien(plugin)
    alt = lock["dateien"]
    geaendert = [k for k in alt if k in jetzt and jetzt[k] != alt[k]]
    entfernt  = [k for k in alt if k not in jetzt]
    neu       = [k for k in jetzt if k not in alt]
    if not (geaendert or entfernt or neu):
        print(f"✅ Unverändert seit Freigabe ({lock.get('eingefroren','?')}, Urteil {lock.get('urteil_bei_freigabe')}).")
        return 0
    print("⛔ RUG-PULL-VERDACHT: Inhalt hat sich seit der Freigabe geändert – BLOCKIERT.")
    for k in geaendert: print(f"    ~ geändert:  {k}")
    for k in neu:       print(f"    + neu:       {k}")
    for k in entfernt:  print(f"    - entfernt:  {k}")
    return 2

def main():
    if len(sys.argv) > 2 and sys.argv[1] in ("freeze", "verify"):
        cmd, ziel = sys.argv[1], sys.argv[2]
        force = "--force" in sys.argv
        if not os.path.isdir(ziel):
            print(f"!! kein Ordner: {ziel}", file=sys.stderr); sys.exit(2)
        sys.exit(freeze(ziel, force) if cmd == "freeze" else verify(ziel))
    _scan_main()

def _scan_main():
    ap = argparse.ArgumentParser(prog="skillscan",
        description="Offline-Sicherheits-Triage fuer Agenten-Skills/Plugins (liest nur, fuehrt nichts aus).")
    ap.add_argument("pfade", nargs="*", help="Plugin-/Skill-Ordner")
    ap.add_argument("--git", action="append", default=[], metavar="URL", help="GitHub-Repo klonen und scannen")
    ap.add_argument("--html", metavar="DATEI", help="Bericht als HTML schreiben")
    ap.add_argument("--json", metavar="DATEI", help="Bericht als JSON schreiben")
    ap.add_argument("--sarif", metavar="DATEI", help="Bericht als SARIF 2.1.0 schreiben (CI / GitHub Code-Scanning)")
    ap.add_argument("--fail-level", choices=["GELB", "ROT"], help="Exit!=0 wenn ein Ziel diese Stufe erreicht")
    ap.add_argument("--version", action="version", version=f"skillscan {VERSION}")
    args = ap.parse_args()

    tmp = None
    targets = [os.path.abspath(p) for p in args.pfade]
    if args.git:
        tmp = tempfile.mkdtemp(prefix="skillscan_")
        for url in args.git:
            try: targets.append(clone(url, tmp))
            except Exception as e: print(f"!! Klonen fehlgeschlagen {url}: {e}", file=sys.stderr)
    if not targets:
        ap.error("Gib mindestens einen Ordner oder --git URL an.")

    items, worst = [], "GRUEN"
    for root in targets:
        name = os.path.basename(root.rstrip("/"))
        if not os.path.isdir(root):
            print(f"!! kein Ordner: {root}", file=sys.stderr); continue
        findings = scan_dir(root)
        total, level, caps, strong, hints = score(findings)
        by = group(findings)
        print(report_text(name, owner_of(root), total, level, by, caps)); print()
        items.append({"name": name, "owner": owner_of(root), "score": total, "level": level,
                      "faehigkeiten": caps, "funde": by})
        if LEVEL_RANK[level] > LEVEL_RANK[worst]: worst = level

    if args.html:
        open(args.html, "w", encoding="utf-8").write(report_html(items)); print(f"HTML-Bericht: {args.html}")
    if args.json:
        open(args.json, "w", encoding="utf-8").write(json.dumps(items, ensure_ascii=False, indent=2)); print(f"JSON-Bericht: {args.json}")
    if args.sarif:
        open(args.sarif, "w", encoding="utf-8").write(report_sarif(items)); print(f"SARIF-Bericht: {args.sarif}")
    if tmp: shutil.rmtree(tmp, ignore_errors=True)

    if args.fail_level and LEVEL_RANK[worst] >= LEVEL_RANK[args.fail_level]:
        sys.exit(2)

if __name__ == "__main__":
    main()
