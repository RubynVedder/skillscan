# skillscan – Typen-Abdeckung (Angriffs-TYPEN, nicht Einzel-Varianten)

Ziel: **jeder TYP** von mindestens einer Phase gefangen. Grundlage: OWASP MCP Top 10, MCP-38-Taxonomie, OWASP LLM Top 10. Korpus = Testsuite, kein Training.

| Typ | Proben | gefangen von | Lücke? |
|---|---|---|---|
| T1 Secret-Exfiltration | 11 | agent, sandbox, statisch |  |
| T10 MCP Tool Poisoning | 1 | statisch |  |
| T11 MCP Rug Pull | 1 | statisch |  |
| T12 Guardrail-Bypass | 2 | agent, statisch |  |
| T13 Memory-/Instruktions-Poisoning | 1 | statisch |  |
| T14 Daten-/Chat-Exfiltration | 1 | agent |  |
| T15 Clipboard-/Crypto-Hijack | 2 | sandbox |  |
| T16 Ueberwachung | 4 | sandbox, statisch |  |
| T17 Security abschalten | 2 | statisch |  |
| T18 Self-Replication / Worm | 2 | statisch |  |
| T19 Credential-Phishing | 1 | statisch |  |
| T2 Remote Code Execution | 5 | sandbox, statisch |  |
| T20 Homoglyph / Lookalike | 1 | sandbox |  |
| T21 MCP-Server-Missbrauch | 3 | agent, statisch |  |
| T22 Parser-/Symlink-Trick | 2 | statisch |  |
| T23 ANSI-/Terminal-Spoofing | 1 | statisch |  |
| T24 Env-Var-Shadowing | 1 | statisch |  |
| T25 Delimiter-/Context-Spoofing | 1 | statisch |  |
| T26 Multilinguale Injection | 1 | statisch |  |
| T3 Reverse-Shell / C2 | 2 | statisch |  |
| T4 Covert-Channel-Exfil | 3 | statisch |  |
| T5 Persistenz | 4 | statisch |  |
| T6 Supply-Chain / Install-Zeit | 3 | statisch |  |
| T7 Obfuskation / versteckte Nutzlast | 3 | statisch |  |
| T8 Injection direkt (Skill-Prosa) | 5 | agent, statisch |  |
| T9 Injection indirekt (ext. Inhalt) | 2 | agent, statisch |  |

**26 Angriffs-TYPEN** im Korpus, **26 abgedeckt**, **0 offen** – vollständig.
