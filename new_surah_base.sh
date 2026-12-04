#!/bin/sh
# Usage: new_surah_base.sh <surah-folder> <surah-name> <video-seconds>
# Builds <surah-folder>/base.mp4 from 6 fresh, never-used real-footage clips and records
# them in backgrounds_used.json. final.sh then uses it as the background input.
set -e
cd "$(dirname "$0")"
python3 backgrounds.py "$1/base.mp4" "$(python3 -c "print(float('$3')+2)")" "$2" 6
