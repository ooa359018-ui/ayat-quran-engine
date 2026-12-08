#!/bin/bash
# Full-surah long video, end to end and resumable.
#
#   ./build_long.sh SURAH NUM_AYAHS [N_CLIPS] [--dry-run]
#   e.g. ./build_long.sh 55 78 6
#
# Steps, each of which picks up where a killed run left off:
#   1. fetch_surah.py      downloads the ayah audio if it is missing
#   2. make_part.py        prep (frames, audio, timings) + background + the quality render
#   3. pack_upload.py      the 640x346 copy the browser uploads, under the size cap
#
# make_part.py is the resumable one: it keeps prep, the background and every finished
# render segment, and exits 3 when it ran out of its time budget. This loop just calls it
# again until it exits 0, which is why the same command finishes a 10-minute surah across
# however many runs it takes.
#
# The tag is always "full" so the noon slot's prep.py finds full/upload.mp4.
set -u
cd "$(dirname "$0")"

S=${1:?usage: build_long.sh SURAH NUM_AYAHS [N_CLIPS] [--dry-run]}
N=${2:?usage: build_long.sh SURAH NUM_AYAHS [N_CLIPS] [--dry-run]}
NC=${3:-1}
DRY=0
for a in "$@"; do [ "$a" = "--dry-run" ] && DRY=1; done
D=${AYAT_DIR:-/downloads/ayat}
BUDGET=${AYAT_RENDER_BUDGET:-600}

echo "surah $S, $N ayahs, $NC clips, render budget ${BUDGET}s per pass"
echo "  master -> $D/surah$S/full/small.mp4"
echo "  upload -> $D/surah$S/full/upload.mp4"
[ "$DRY" = 1 ] && { echo "dry run, nothing built"; exit 0; }

python3 fetch_surah.py "$S" "$N" || { echo "fetch failed"; exit 1; }

pass=0
while :; do
  pass=$((pass + 1))
  echo "--- pass $pass ---"
  AYAT_RENDER_BUDGET=$BUDGET python3 make_part.py "$S" "$N" 1 "$N" full "$NC"
  rc=$?
  if [ $rc -eq 0 ]; then
    break
  elif [ $rc -eq 3 ]; then
    echo "budget spent, resuming"
    continue
  else
    echo "make_part.py failed with $rc"
    exit $rc
  fi
done

# The cap here is the browser one (TikTok refuses above ~25 MB), not 8: an 8 MB target on a
# 36-minute surah asked for a 1 kbps video, and pack_upload dutifully encoded one. Dec 6.
python3 pack_upload.py "$D/surah$S/full/small.mp4" "$D/surah$S/full/upload.mp4" --target-mb=22 --max-mb=25
echo "done: $D/surah$S/full/upload.mp4"
echo "next: python3 prep.py --day <the day this airs>"
