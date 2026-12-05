#!/bin/bash
# Kahf in 3 parts + single full: ayahs 1-33, 34-69, 70-110. Needs surah18 audio (fetch_surah.py).
cd /downloads/ayat-repo
python3 fetch_surah.py 18 110
for spec in "1 33 p1" "34 69 p2" "70 110 p3"; do set -- $spec
  python3 make_part.py 18 110 $1 $2 $3 >> /tmp/render.log 2>&1; date +%T > /tmp/r_$3.done
done
cd /downloads/ayat/surah18
printf "file 'p1/small.mp4'\nfile 'p2/small.mp4'\nfile 'p3/small.mp4'\n" > cat.txt
python3 /downloads/ayat-repo/pack_upload.py kahf_full.mp4 kahf_full_25.mp4 --target-mb=8
echo done > /tmp/alldone.txt
