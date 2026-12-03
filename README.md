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


## Backgrounds: no repeats (added Dec 4)
Every video must use a background no earlier video on the account has used.
`backgrounds.py` picks the next unused id from `backgrounds_used.json`, records it,
and renders it (16 palettes x endless seeds, so supply never runs out).
- Shorts: call `build_video(name, ayahs)` with no `clips`; it picks a fresh background.
- Full surahs: before the final render, run
  `python3 backgrounds.py base.mp4 <duration_seconds+2> <surah-name>` in the surah folder
  and use that `base.mp4` as the background input (no `-stream_loop` needed).
Commit `backgrounds_used.json` with every video so the history stays true.
