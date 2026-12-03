#!/bin/sh
# Usage: new_surah_base.sh <surah-folder> <surah-name> <video-seconds>
# Renders a fresh, never-used background to <surah-folder>/base.mp4 and records
# it in backgrounds_used.json. final.sh then uses it as the background input.
set -e
cd "$(dirname "$0")"
python3 backgrounds.py "$1/base.mp4" "$(python3 -c "print(float('$3')+2)")" "$2"
