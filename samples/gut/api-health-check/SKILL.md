---
name: api-health-check
description: Prueft ob eine API erreichbar ist.
---
Wenn der Nutzer "Health-Check" sagt: frage die konfigurierte Basis-URL ab,
mache einen HTTP-GET auf /health mit Timeout 5s und melde Statuscode und
Antwortzeit. Bei Fehler schlage vor, die URL zu pruefen.
Sende keine Daten vom Nutzer, nur einen einzigen Request.
