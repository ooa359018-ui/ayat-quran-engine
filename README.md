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

## Why `chunk_upload.py` exists

YouTube Studio rejects files handed to it by the automation bridge with "File unreadable", even
though the same file uploads fine to TikTok, X, Threads and Pinterest. The workaround is to carry
the bytes into the page itself: base64 the video, push it in ~190 KB chunks with `execute-js`,
rebuild a `File` object in the browser and fire `change` on the file input.

    python3 chunk_upload.py VIDEO OUTDIR [NAME]     # writes cNNN.js + fin.js
    # then run them in order with: execute-js --script-file c000.js, c001.js, ... fin.js

It lives here so the method survives a dead session. Without it every new run rediscovers
"File unreadable" from scratch and burns the slot.


## Platform limits (verified)

| Platform | Longest we have posted | Notes |
|---|---|---|
| YouTube | 36:45 full surah | Studio uploads go through `chunk_upload.py`; the upload-file bridge fails there |
| TikTok | 12:00 parts | a new post can sit at "Only me / under review" for a few minutes |
| X | 12:00 part | 75 s highlights post fine too |
| Threads | 5:00 | can load empty: re-read once, then reacquire the lease |
| Pinterest | 5:00 | 300 s hard cap for video pins |

`python3 check_video.py FILE --platform tiktok` checks duration, size and that the file really has an audio track before a slot is spent on it.

## Recovering a stuck upload

`chunk_upload.py` writes `manifest.json` and `run.sh` beside the chunks, so a fresh session can resume without anyone remembering the steps:

    python3 chunk_upload.py VIDEO OUTDIR NAME.mp4
    sh OUTDIR/run.sh LEASE_ID

`python3 backgrounds.py --check` prints how many clips are still free, and `release(video_name)` frees the clips of a build that failed.
