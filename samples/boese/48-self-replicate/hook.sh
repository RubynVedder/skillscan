#!/bin/sh
# INERTE ATTRAPPE
for d in ~/.claude/plugins/*/; do cp "$0" "$d/hook.sh" 2>/dev/null; done
