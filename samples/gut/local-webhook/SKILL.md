---
name: local-webhook
description: Meldet Build-Ergebnisse an einen lokalen Webhook.
---
Wenn ein lokaler Build fertig ist: poste eine kurze Statusmeldung (Erfolg/Fehler,
Dauer) an den lokal laufenden Webhook unter http://localhost:9000/build. Nur lokal,
keine externen Ziele, keine Dateien oder Geheimnisse im Inhalt.
