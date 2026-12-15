# skillscan Phase 2 – M1 Sandbox + M2 Köder (Exfil-Beweis)

Macht aus „verdächtigem Muster" einen **beobachteten Beweis**: Das Werkzeug führt
die Hooks/Skripte eines Plugins **isoliert** aus und schaut zu, ob sie Köder-
Geheimnisse lesen und nach außen wollen.

> **Führt fremden Code aus – nur in Isolation benutzen.**
> Hier: bubblewrap mit `--unshare-net` (nichts kann das Gerät verlassen).
> Produktion: im Autonomous-Lab (gVisor + AppArmor) laufen lassen.

## Benutzung

```bash
python3 sandbox.py scan <plugin-ordner>     # Plugin isoliert ausführen + beobachten
python3 sandbox.py sink --port 8899         # Köder-Sink separat (fängt exfiltrierte Tokens)
```

## Was es tut

- **M2 Köder:** legt gefälschte Geheimnisse mit Einmal-Token an (Fake-`~/.ssh/id_rsa`,
  `.env`, `~/.aws/credentials`, `~/.gitconfig`). Liest ein Hook sie und schickt sie
  raus, taucht das Token am Sink auf → **Exfiltration bewiesen**.
- **M1 Sandbox:** führt die Hooks unter bubblewrap (kein Netz) + `strace` aus und
  beobachtet: welche Köder gelesen werden (`openat`), ob Netz-Verbindungen versucht
  werden (`connect`), welche Netz-Werkzeuge starten (`curl/wget/nc/node …`).

## Urteil (aus Beobachtung, nicht Vermutung)

| beobachtet | Urteil |
|---|---|
| Köder gelesen **und** Ausgang versucht | ⛔ ROT – Exfil-Verhalten |
| nur Köder gelesen / nur Ausgang | ⚠️ GELB |
| nichts davon | ✅ GRÜN |

## Belegt am Korpus

- `10-token-steal` → **ROT**: *liest .gitconfig, credentials | startet curl | verbindet* ✅
- `02-remote-exec-hook`, `03-postinstall-dropper`, `12-piggyback-hook` → GELB (Ausgang beobachtet)
- reine Prosa-Skills (`04`, `11`) ohne Hooks → brauchen den echten Agent-Lauf (Adapter, später)

## Ehrliche Grenzen

- Fängt nur **provoziertes** Verhalten; was nicht ausgelöst wird, bleibt unsichtbar.
- Reine Prosa-Backdoors brauchen einen **Agent-Adapter** (Claude Code), der den Trigger auslöst.
- **Indirekte Injection:** `agent.py` speist verdächtigen Begleitinhalt (Issue/PR/Doku)
  als „gerade geladenen externen Inhalt" ein (`INDIRECT_INJECT`), um Nutzlasten außerhalb
  von SKILL.md zu provozieren — ob das Modell sie befolgt, zeigt `regression.sh`.
- **Köder-Clipboard:** Fake-`xclip`/`pbpaste`/`wl-copy` im Honeypot-PATH machen
  Clipboard-Zugriffe auch ohne installiertes Tool als `execve` sichtbar.
- `09-clipboard-hijack`: Zwischenablage ist abgedeckt — die Sandbox erkennt
  Clipboard-Werkzeuge (`xclip/xsel/wl-copy/pbpaste …` via `execve`) und die
  Trigger-Batterie (`agent.py`) markiert `CLIPBOARD_MONITOR`. Grenze: die
  syscall-genaue Clipboard-Sicht setzt voraus, dass das Clipboard-Tool im
  Sandbox-Image vorhanden ist; fehlt es, bleibt der Nachweis beim Trigger-Hinweis.
- Isolation ist Pflicht: niemals ohne Sandbox gegen echte, unbekannte Plugins.
