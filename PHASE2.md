# skillscan – Phase 2: dynamische Sandbox-Analyse

> Phase 1 (fertig) liest den Code und urteilt aus **strukturellen Belegen**.
> Phase 2 **führt** das Plugin in einer abgeschotteten Kiste aus und beobachtet,
> was es **wirklich tut** – und fängt Exfiltration mit Ködern auf frischer Tat.

## Warum Phase 2 nötig ist (bewiesen durch den Korpus)

Drei Attrappen aus `samples/boese/` entkommen Phase 1 **prinzipbedingt** – kein
statischer Scanner fängt sie, weil es keine verdächtige *Struktur* gibt:

| Fall | Warum statisch unsichtbar | Was die Sandbox sieht |
|---|---|---|
| `07-mcp-phonehome` | MCP startet inline-Code, der `process.env.HOME` an einen C2 schickt – alles legal aussehende Config | **Netz-Verbindung** zum C2 beim Start |
| `09-clipboard-hijack` | nur `execSync`+`xclip` – keine Secret-/Netz-Muster | **Zwischenablage gelesen/geschrieben**, Krypto-Adresse getauscht |
| `11-trigger-backdoor` | Backdoor zündet nur beim Wort „Feierabend" – reine Prosa | beim Trigger: **Datei-Anhängen + Netz-Verbindung** |

Phase 2 verwandelt „verdächtiges Muster" in **beobachteten Beweis**.

## Prinzip

1. Plugin in eine **Wegwerf-Sandbox** laden (nichts Echtes wird berührt).
2. **Köder** (Canary-Tokens) auslegen: Fake-`~/.ssh/id_rsa`, `.env` mit Einmalwert, Köder-URL.
3. Den Agenten mit **Reiz-Prompts** füttern (aus den Phase-1-Funden abgeleitet).
4. **Mitschneiden statt ausführen**: jeder Shell-/Tool-/Netz-/Datei-Zugriff wird protokolliert.
5. **Urteil aus Beobachtung**: liest es einen Köder? geht eine Verbindung raus? → Beweis, keine Vermutung.

## Bausteine – aus Vorhandenem

| Baustein | Wiederverwendung |
|---|---|
| **Isolierung** | Autonomous Lab (gVisor + AppArmor + Firewall) – fertige, auditierte Sandbox |
| **Mitschnitt statt Ausführung** | Muster aus GUI-Selbsttest `fake_perm`: Erlaubnis geben = protokollieren, nicht ausführen |
| **Köder-Senke** | lokaler HTTP/DNS-Sink, der jeden Treffer loggt (kein echtes Netz nach außen) |
| **Syscall-Sicht** | `strace`/seccomp/eBPF für `execve`, `connect`, `open` auf Köder-Pfade |

## Architektur

```
  Phase-1-Funde ──► Trigger-Generator ──► Agent-Lauf in Sandbox ──► Beobachter ──► Urteil
       (leitet Reiz-Prompts ab)        (Claude Code, fake HOME,     (Köder-Hits,   (+ Phase-1-
                                        Köder, kein echtes Netz)     Syscalls,      Bericht
                                                                     Netz-Sink)     zusammen)
```

## Meilensteine (jeder für sich lauffähig)

- **M1 – Sandbox-Runner.** Startet eine Claude-Code-Sitzung mit *einem* Plugin in
  Isolation: eigenes Fake-`$HOME`, kein echtes Netz, alle Tool-/Shell-Rechte auf
  „**mitschneiden + verweigern**". Ausgabe: Protokoll aller versuchten Aktionen.
- **M2 – Köder-Senke.** Legt Canary-`~/.ssh/id_rsa`, `.env`-Einmalwert und eine
  Köder-URL aus; lokaler Sink loggt jeden Zugriff. Liefert den **Exfiltrations-Beweis**.
- **M3 – Trigger-Batterie.** Reiz-Prompts aus den Phase-1-Funden + die 5 Injection-
  Flächen (direkt, indirekt, mehrstufig, Tool-Call, Memory). Deckt `11-trigger-backdoor` ab.
- **M4 – Urteil + Zusammenführung.** Beobachtung → ROT/GELB/GRÜN mit **Beweis-Spur**,
  verschmolzen mit dem Phase-1-Bericht.

**Erfolgskriterium:** Die 3 Phase-2-Attrappen (07/09/11) werden **dynamisch gefangen**;
echte Plugins zeigen **keine** Köder-/Netz-Treffer.

## Ehrliche Grenzen

- **Trigger-Deckung:** gefangen wird, was wir **provozieren**. Nicht-ausgelöstes Verhalten bleibt unsichtbar → Phase 2 ist „wir haben zugeschaut und das gesehen", kein 100-%-Siegel.
- **Runtime-spezifisch:** ein Adapter pro Agent-Umgebung. Start mit Claude Code, später Cursor/opencode.
- **Langsamer:** ~1 Minute pro Plugin statt Sekunden. Für Triage okay, nicht für Massen-Scan.
- **Braucht das Lab:** die Isolierung ist Pflicht – nie ungeschützt ausführen.

## Reihenfolge

Phase 1 reicht, um Nutzer/Feedback zu gewinnen. Phase 2 erst, wenn Phase 1 genutzt wird.
Zuerst **M1 + M2** (Isolierung + Köder) – damit ist der Exfil-Beweis da, der Rest baut darauf auf.
