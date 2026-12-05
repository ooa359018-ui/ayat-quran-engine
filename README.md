# ayat-quran-engine

Daily Quran short-video and ayah-image generator for the آيات pages (TikTok, YouTube, Instagram, Facebook, X).

## Style (v2)
- 1024x576 black canvas, rounded-corner inset (radius 64) with graded nature footage
- Word-by-word Amiri Quran calligraphy synced to Abdul Basit (Murattal) recitation
- Audio loudnorm I=-15 LUFS, h264 crf20, aac 128k, faststart

## Data
- Word timings: quran-align (CC-BY 4.0), Abdul_Basit_Murattal_64kbps
- Text: alquran.cloud quran-uthmani
- Audio: everyayah per-ayah files
- Footage: Coverr (free license). Font: Amiri Quran (OFL)

## Use
    python build_day1.py     # builds the shorts
    python build_image.py    # builds the 1080x1080 ayah image
Requires ffmpeg (with libraqm), Python 3, Pillow.

## Rhythm
Hourly report + channel health, 10-minute improvement cycles, daily run at 8pm Cairo (Al-Kahf Friday morning).


## Backgrounds: real footage, no repeats (updated Dec 4)
Target look (taken from @abo.3aid, the account the user wants us to match): real cinematic
stock footage (misty forests, autumn leaves, mountains and clouds, golden-hour fields,
mosque/old-town architecture), muted moody grade, 1-3 big white Arabic words centred.
Rule from the user: every video must use backgrounds that no earlier video used.
- `pool.json` lists the hand-vetted Coverr clips (no people, no watermarks).
  `python3 fetch_pool.py` downloads them to `$AYAT_DIR/pool`.
- `backgrounds.py` picks clips never used before, records them in `backgrounds_used.json`,
  grades them, ping-pongs each clip so loops are smooth and cuts between them.
  It raises an error when the pool runs out, so a repeat can never happen silently: add more
  vetted clips to `pool.json` first.
- Shorts: `build_video(name, ayahs)` with no `clips` takes 3 fresh clips.
- Full surahs: `./new_surah_base.sh <folder> <name> <seconds>` writes `<folder>/base.mp4`
  from 6 fresh clips; `final.sh` uses it as the background input (no `-stream_loop` on a shared file).
Commit `backgrounds_used.json` with every video so the history stays true.

## Shorts are vertical (Dec 5)
`geom.py` owns canvas geometry for the whole chain (background, word frames, mask, ffmpeg chain).
Default is the 16:9 long-form canvas (1024x576). `AYAT_ASPECT=vertical` gives 1080x1920 and moves
the ayah text to 44% height, clear of the caption and button stack TikTok and Shorts paint over
the bottom third. `make_short.py` sets it automatically, so shorts come out vertical while full
surahs stay 16:9.

A 16:9 upload is not a Short on YouTube and is letterboxed on TikTok, so check every short before
posting: `ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 FILE`
must print `1080,1920`.

## If Studio says "File unreadable"
Almost always a poisoned upload dialog, not a bad video. It happens when a partial or empty file
was attached first, for example `fin.js` run before every chunk. `fin.js` now refuses to attach
unless the base64 buffer length matches the file byte for byte. Recovery: close the dialog, reopen
`.../videos/upload?d=ud`, and run `sh run.sh LEASE_ID` once, cleanly. Never re-click a dialog that
already failed; it keeps rejecting good files.

## Thumbnails for the long videos
`python3 thumb.py --clip CLIP --title 'سورة X' --sub '45:1-37' --out thumb.jpg` writes a 1280x720
JPEG in the same graded look, using a clip the video itself already uses so the thumbnail matches
what plays. It refuses to write when the band behind the words is too bright. Set it in Studio on
the details page ("Upload file" under Thumbnail) before publishing. Shorts do not take a custom
thumbnail; leave them to the auto frame.

## One post log, no double posting
`posts.jsonl` is the append-only record of everything published, and `log_post.py` reads and writes it:

    python3 log_post.py check --platform youtube --file FILE   # exit 1 = already posted there
    python3 log_post.py add --platform youtube --url URL --file FILE --title 'سورة X' --kind short
    python3 log_post.py list --day 2026-12-05

`add` refuses a record with no URL, because an unverified post is not a post. Check before every
upload and log after the URL is confirmed; the hourly digest reads this file instead of memory.
