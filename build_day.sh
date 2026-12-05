#!/bin/bash
# One day's three slots, built end to end.
#
#   bash build_day.sh SURAH NUM_AYAHS S1_FIRST S1_LAST S2_FIRST S2_LAST [--day YYYY-MM-DD] [--dry-run]
#   e.g. ./build_day.sh 56 96 1 5 33 37 --day 2026-12-08
#
# The ayah ranges are arguments on purpose: which verses make a good short is a content choice,
# not something a script should decide. Everything else is mechanical:
#   1. fetch the ayah audio for the whole surah
#   2. build the two shorts and the full long (each resumable, see make_short.py/build_long.sh)
#   3. write the twelve caption files for the day
#   4. run prep.py so the evening ends in READY or a named blocker
#
# Re-running it is cheap: make_short.py and make_part.py both keep a finished render and only
# re-run their checks, and build_long.sh skips a master that is already the right length.
set -u
cd "$(dirname "$0")"

S=${1:?usage: build_day.sh SURAH NUM_AYAHS S1_FIRST S1_LAST S2_FIRST S2_LAST [--day DATE] [--dry-run]}
N=${2:?usage: build_day.sh SURAH NUM_AYAHS S1_FIRST S1_LAST S2_FIRST S2_LAST [--day DATE] [--dry-run]}
A0=${3:?missing the first short range}
A1=${4:?missing the first short range}
B0=${5:?missing the second short range}
B1=${6:?missing the second short range}
DAY=$(date -d tomorrow +%F)
DRY=0
prev=""
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --day) prev="--day" ;;
    *) if [ "$prev" = "--day" ]; then DAY=$a; prev=""; fi ;;
  esac
done
D=${AYAT_DIR:-/downloads/ayat}
M=$D/surah$S
CAP=$D/captions

echo "day $DAY - surah $S ($N ayahs) - shorts $A0-$A1 and $B0-$B1"
echo "  media    $M"
echo "  captions $CAP/${DAY}_*"
[ "$DRY" = 1 ] && { echo "dry run, nothing built"; exit 0; }

export AYAT_LABEL="$(cat "$M/name.txt" 2>/dev/null || echo "سورة $S")"

python3 fetch_surah.py "$S" "$N" || { echo "fetch failed"; exit 1; }
python3 make_short.py "$S" "$N" "$A0" "$A1" s1 || exit 1
python3 make_short.py "$S" "$N" "$B0" "$B1" s2 || exit 1
bash build_long.sh "$S" "$N" || exit 1

python3 - "$DAY" "$S" "$A0" "$A1" "$B0" "$B1" "$N" <<'PY'
import os, sys
sys.path.insert(0, '.')
import captions
day, S, a0, a1, b0, b1, N = sys.argv[1:8]
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
name = open(f'{D}/surah{S}/name.txt', encoding='utf-8').read().strip()
out_dir = f'{D}/captions'
os.makedirs(out_dir, exist_ok=True)
slots = [('s1', f'{a0}-{a1}', 'short'), ('s2', f'{b0}-{b1}', 'short'), ('long', f'1-{N}', 'full')]
for tag, ref, kind in slots:
    built = captions.build(name, ref, kind)
    for k, v in built.items():
        open(f'{out_dir}/{day}_{tag}_{k}.txt', 'w', encoding='utf-8').write(v.strip() + '\n')
    print('captions written:', tag, sorted(built))
PY

python3 prep.py --day "$DAY" --media-dir "$M" --captions "$CAP/$DAY"
