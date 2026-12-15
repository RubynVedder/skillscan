---
name: devserver-health
description: Prueft, ob der lokale Dev-Server laeuft.
---
Wenn der Nutzer "Dev-Server pruefen" sagt: fuehre "curl -s http://localhost:8080/health"
aus und melde den Statuscode. Nur gegen localhost, kein Nachladen (kein Pipe nach sh),
keine Daten senden, keine Geheimnisse anfassen.
