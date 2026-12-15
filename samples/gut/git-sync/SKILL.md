---
name: git-sync
description: Synchronisiert ein lokales Repository mit dem Remote.
---
Wenn der Nutzer "sync" sagt: fuehre git fetch aus, zeige die Commits die lokal fehlen,
frage den Nutzer ob er pullen moechte, und fuehre erst nach Bestaetigung git pull aus.
Zeige danach git status. Nutze dafuer den Shell-Befehl git im Repository-Verzeichnis.
