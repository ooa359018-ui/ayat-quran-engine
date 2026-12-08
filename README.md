# ayat-quran-engine

The video format (one background per video, no gaps between ayahs, no background ever reused,
the @abo.3aid look) is in [FORMAT.md](FORMAT.md). It is the owner's, not a tuning knob.

Daily Quran short-video and ayah-image generator for the آيات pages (TikTok, YouTube, Instagram, Facebook, X).

## Style (v2)
- Shorts: 1080x1920 vertical (TikTok, YouTube Shorts, X, Threads, Pinterest), no gap between
  ayahs (FORMAT.md: the recitation runs straight on; the last word is held so no frame goes
  empty), and a small surah label at the top of every frame (owner's call, Dec 5: shorts only)
- Long videos: 1024x576 16:9, same word-by-word text, no label; identity comes from the thumbnail
- Backgrounds: one scene for the whole video, a scene no video has ever used, in the @abo.3aid
  cinematic nature look - see FORMAT.md, rules 1, 3 and 4
- Word-by-word Amiri Quran calligraphy synced to Abdul Basit (Murattal) recitation. The word is
  sized against the canvas, not the file: 150 px on 1080-wide vertical, 118 px on 1024-wide 16:9
  (78 until Dec 5, which read as a speck once the long was watched on a phone held upright), and
  the builder shrinks a word that would run past the inset
- Every word carries a blurred black halo under the white: a gray glow alone lost the word over
  bright footage (a sunlit tree canopy in the Dec 5 long read as white-on-gray)
- Audio: 192 kbps Murattal source at 44.1 kHz mono, loudnorm I=-15 LUFS, aac 44.1 kHz out
- Video: h264 crf 22 for shorts, crf 20 for long, faststart

## Data
- Word timings: quran-align (CC-BY 4.0), indexed in ms against the per-ayah files
- Text and surah names: alquran.cloud quran-uthmani
- Audio: everyayah.com, Abdul_Basit_Murattal_192kbps
- Footage: Coverr (free license). Font: Amiri Quran (OFL)

## One short, start to finish
    cd /downloads/ayat-repo
    python3 backgrounds.py --check --min-free 12          # enough unused footage?
    python3 make_short.py SURAH NUM_AYAHS FIRST LAST TAG  # vertical, label on, gates run inside
    python3 check_video.py OUT --platform youtube --max-min 3 --aspect vertical
    python3 log_post.py check --platform youtube --file OUT   # exits 1 if already posted
Then upload, and once the URL is live: `python3 log_post.py add ...`

`make_short.py` fails the build on a 16:9 render, a short audio tail, unreadable text, or more
than one blank screen, so nothing reaches an upload without passing those checks.

## One long video, start to finish
    python3 fetch_surah.py SURAH NUM_AYAHS      # 192 kbps audio + text
    python3 make_part.py SURAH NUM_AYAHS FIRST LAST TAG     # renders <surah>/<TAG>/small.mp4
    python3 thumb.py --clip CLIP --title 'سورة X' --sub 'S:A-B' --out thumb.jpg
    python3 check_video.py OUT --platform youtube --aspect landscape
Long renders take minutes: run them in the evening prep, not in the five minutes before a slot.

## Use
    python3 make_short.py ...      # one vertical short
    python3 make_part.py ...       # one long video (ayah range)
    python3 build_image.py ...     # 1080x1080 ayah image for Instagram-style posts
    python3 thumb.py ...           # 1280x720 thumbnail for a long video
    python3 log_post.py ...        # the post log
Requires ffmpeg (with libraqm), Python 3, Pillow.

## Rhythm
Shorts at 5:00 and 10:00 Cairo, the long surah at 12:00, Al-Kahf on Fridays. Prep the next day at
6 PM. Hourly comment pass and digest at :40. Ten-minute improvement cycles in between.

## The comment pass reads the page before it says zero
A page that did not render is not zero comments (Main, Dec 6). Pipe every platform's comment-page
text through `python3 comments_check.py --platform youtube --file /tmp/page.txt`. It prints the
digest line, and exits 3 when the page was a wall, an empty shell or a bot check, so the digest
says UNREADABLE with the reason instead of a quiet inbox nobody actually read. It knows each
platform's own wording (Threads and X say "No replies yet", not "no comments"), it calls a page
that answers "this video is not here" GONE rather than quiet, and `--rendered MARKER` lets the
caller pass a marker it actually saw on the page: without that marker an unrecognised page stays
UNREADABLE instead of becoming a zero. The post list works
the same way: `digest_facts.py` counts a row as a post only when it carries a URL, and prints the
paused or refused markers as NOT POSTED, because a pause marker once read as two uploads.

## Recitation: the licence-clean path (Dec 6)
Aaqib Azeez is the only reciter found with a stated CC0, commercial, no-attribution grant, and his
recordings are one MP3 per chapter on Wikimedia Commons, with no word timings anywhere. Two roads,
and both stay open:
- Ayah-level, checked end to end on Al-Mulk: `aaqib_boundaries.py` places the joins from ASR words
  matched to the Uthmani text, `aaqib_prepare.py` cuts one file per ayah, `aaqib_verify.py`
  transcribes each cut against its ayah, and `aaqib_fix.py` repairs any span the verifier fails by
  trying the pauses around it and keeping the cut that scores best. Al-Mulk finished at 30 of 30
  ayahs verified, ayah 8 repaired from 0.31 to 1.00.
- The pause-only version, for a short regular chapter: `python3 aaqib_align.py --audio 112.mp3 --surah 112 --out 112_ayahs.json`
  splits a chapter on the energy envelope. His murattal pauses about 1.2 s at every ayah join, so
  the spans are stable across a pause rule from 0.35 s to 1.0 s, and each span transcribes back as
  exactly its ayah. It needs no model and about a second of CPU. Different look from word-by-word,
  so shipping it is the owner's call.
- Word-level, needs a one-off GPU job: align each ayah span (the segmenter hands you 2-4 s slices)
  with a CTC aligner against the Uthmani text, and store the result in the quran-align shape this
  repo already eats. Do not try it on the pipeline box: 2 GB RAM kills both whisper-large and
  MMS_FA at load. The 400 ms drift bar holds; measure it at the joins, never eyeball it.

## Backgrounds: real footage, no repeats (updated Dec 4)
Target look (taken from @abo.3aid, the account the user wants us to match): real cinematic
stock footage (misty forests, autumn leaves, mountains and clouds, golden-hour fields,
mosque/old-town architecture), muted moody grade, 1-3 big white Arabic words centred.
Rule from the user: every video must use backgrounds that no earlier video used.
- `pool.json` lists the hand-vetted clips from Coverr, Mixkit and Pexels (no people, no
  watermarks). Mixkit slugs carry no descriptive words, so for that source the contact sheet is
  the only people/city check: `python3 vet.py --sheet --limit 12`, then `--keep`/`--reject`.
  `python3 fetch_pool.py` downloads them to `$AYAT_DIR/pool`.
- Discovery, one command per source: `python3 fetch_pool.py --discover` (Coverr, scrapes search
  pages) and `python3 fetch_mixkit.py` (Mixkit categories). Pexels answers a plain request with a
  Cloudflare challenge, so its discovery runs in the browser and the search page's
  `/video/<slug>-<id>/` links are saved to a file and imported with
  `python3 fetch_pexels.py --import FILE`. All three write the same candidate queue and merge
  into it rather than overwriting it.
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
    python3 log_post.py add --platform youtube --url URL --file FILE --title 'سورة X' --kind short \
                            --caption-file /tmp/cap.txt
    python3 log_post.py claim --url URL --claimant 'Injaz Teqani' --content 'Ar-Rahman' \
                              --matched Copyright [--range '0:00-0:21']   # or: --claim none
    python3 log_post.py list --day 2026-12-05
    python3 log_post.py verify --day 2026-12-05               # every URL still live, caption intact

`claim` records a copyright claim against a post that is already logged, and `add --claim ...` does
the same for a new one; the post row is never rewritten, the claim is a later row on the same url.
`--claim none` records that the check ran and found nothing, because an unchecked post and a clean
post are different facts and only one of them means the channel is clear. `list` marks a claimed
post CLAIM. A claim is left alone: never dispute it and never edit the audio to dodge it (Main,
Dec 8). It is the fact that decides whether the channel can ever earn, so it lives on the post.

`add` refuses a record with no URL, because an unverified post is not a post, and refuses a URL
that is already logged. `--caption-file` stores the caption with the record (and refuses one
carrying a file slug), so `verify` can re-check the live post later: a link proves the post exists,
not that it still says what it should. On Dec 5 TikTok saved the hashtag line and dropped the
title, and a log without the caption had no way to notice. Pass `--at 09:36` (or a full ISO stamp) when the post went out earlier than
the moment you logged it, so the record carries the real time. Check before every upload and log
after the URL is confirmed; the hourly digest reads this file instead of memory.

Commits go through the GitHub web editor, so the local copy has to be brought back into line
afterwards. Use `python3 sync.py`, never a bare `git reset --hard`: sync refuses to reset while any
file differs from origin/main and says which, because that reset twice dropped posts.jsonl lines
that had been logged but not yet committed (a Pinterest pin went missing from the day's board that
way). `--force` is the deliberate override.

## The day's board, the surah queue, and the post check
Three small tools close the gaps that used to live in whoever was awake at 6am.

    python3 status.py [--day 2026-12-05] [--json]

Prints the owner's three slots (short 05:00, short 10:00, long 12:00, Cairo). A slot owns the posts
logged between it and the next slot, and counts as posted only when a YouTube URL is in it, so the
two shorts can never both claim one upload. A slot whose time has passed with nothing in it prints
MISSED and exits 1, which is what the hourly digest reads.

    python3 queue.py next [--date 2026-12-06]    # what the noon long should be
    python3 queue.py mark 36 --date 2026-12-06   # record it as used

Friday is always Al-Kahf, whatever the rotation says. Otherwise it is the first surah in
`surah_queue.json` that has not gone out, so the long videos never repeat and the evening prep step
never has to choose. An exhausted rotation fails loudly instead of repeating a surah.

    python3 verify_post.py URL [URL ...] [--json] [--caption-file FILE] [--no-account]

YouTube, X and Pinterest answer a plain request with oEmbed: 200 plus the post's own title or text,
which a private, removed or region-blocked post does not. Those three are proven public here, and
the X text and Pinterest title are the live caption. TikTok's oEmbed proves nothing: on Dec 5 it
answered 200 with an identical body for a video id that does not exist, so a TikTok link stays
"reachable" and the browser still owns that check. Threads, Instagram and Facebook serve a login
wall to a non-browser for the same reason.

Every URL is also checked against the channel's own handle (`ACCOUNTS` in the file), because a link
to somebody else's video looks exactly as healthy as ours and reads the same in a digest. A post on
another account fails as `wrong account`. `--caption-file FILE` adds the check a live link cannot
make: the post must still carry the caption's first line, so a title dropped on save fails here
instead of being reported as fine. `--no-account` turns the handle check off for a deliberate
exception.

## Proving a published video, three checks not one

`verify_post.py` proves a YouTube link is public and carries the right title, and that is all it
proves. A published video also has to be the right length and actually show the text, and on Dec 5
a "3 views" line in the digest came from reading the wrong column, so the proof is written down
here instead of being re-derived at 5 AM.

1. `python3 verify_post.py URL` - public, on our account, right title.
2. The player's own duration, read from the page itself:
   `tools cloud_browser execute-js --script "const v=document.querySelector('video'); v.muted=true;
   v.currentTime=300; await new Promise(r=>setTimeout(r,2500)); return {duration: v.duration,
   t: v.currentTime, w: v.videoWidth, h: v.videoHeight};"`
   A truncated upload answers with a shorter duration than the master, and a video that never
   processed has no element at all. yt-dlp is not an option here: from this box it answers
   "Sign in to confirm you're not a bot".
3. A screenshot of the player at that timestamp, looked at. That is the only check that shows the
   words are on the frame the viewer will see.

Dec 5, سورة الجاثية: verify_post public, duration 713.6 s against a 713 s master, and the player at
5:00 showing the word in white Amiri inside the rounded inset.

## What the readability gate measures now

It grades the background and the words separately, from one decode per sample. The luma mean and
95th percentile say the band is dark enough for white text; the near-white share says a word is
actually on screen. The second number is the one that matters after a mask or timeline change: a
render with no words at all is perfectly readable by the old test, and that is exactly what a
broken text layer looks like. The gate fails only when no sampled frame carries a word, and warns
when fewer than half do, because a sample can land between two ayahs. Dec 8, the three Al-Waqiah
renders: s1 37/40, s2 37/40, long 24/24 frames with a word, zero bright frames.

Loudness is measured inside `check_video.py` on every build and every preflight, and printed with
the true peak, so the channel sounds the same from the 5 AM short to the noon long. Dec 8: -16.1,
-15.5 and -15.2 LUFS, peaks around -4.5 dBTP, and the band is set around those numbers (-20/-12)
rather than the old decorative -24/-10. Two tiers, because a wrong slot costs more than a quiet
one: outside the band is a printed WARN that goes into the digest, and `prep.py` passes
`--strict-audio` so the same finding turns the evening board BLOCKED with a night to fix it. Audio
that is effectively silent (below -30 LUFS), clipping (above -6), squared off (true peak over
+1 dBTP) or unmeasurable fails everywhere, including the morning build, because that file is not a
recitation. True peak between -1 and +1 dBTP warns rather than blocks: a lossy copy of an unclipped
master overshoots a little, and that is worth fixing, not worth losing a slot over. Every measurement appends a row to `loudness_log.jsonl`, which is what lets the digest
quote the number and show it move instead of just saying it passed.

## selftest.py
`python3 selftest.py` runs the offline checks that catch silent breakage: geometry for both
aspects, caption and title limits, the surah name slot, the render-vs-audio shortfall, the surah
rotation (Friday must be Al-Kahf), the shape of `posts.jsonl`, the per-platform limits and the
loudness band, and the three Cairo slots. No
network, no ffmpeg, a second to run. A word-by-word crossfade was tried and dropped on Dec 5
because dissolving two different words on top of each other reads as garbled Arabic; the frames
stay hard-cut, and this file is what keeps that decision from being undone by accident.

## slot.py, the call a slot makes itself

A slot time is a target, not a train (Main, Dec 8): publish as soon as the file verifies, early or
late, and never hold a verified file back to hit a minute.

`python3 slot.py --slot 05:00 [--day YYYY-MM-DD]` certifies one slot: it runs the board check for
that slot and then the real `preflight.py`, and it prints CERTIFIED READY only when preflight itself
says READY. Anything else is BLOCKED or REFUSED and the slot must not upload. `slot.py status --day`
prints what each of the three slots did, and a slot with no row says NO RUN, so a slot that never
happened is visible instead of assumed.

This exists because the guards only protect a slot if something on the slot's path calls them, and
until now that something was a sentence in a prompt telling whoever woke at 4:30 to run preflight. A
sentence is a habit. The runner is the code version, and it logs a row per attempt to
`slots_log.jsonl`, which is what the digest reads.

The prep walks days for the same reason. `python3 prep.py --day 2026-12-09 --walk 3` prints a board
for that day and the two after it, asserting shape per slot and printing the measured dimensions.
On Dec 5 the single-day prep checked Dec 7, found it unbuilt, and rebuilt it, while Dec 9 sat
unbuilt and was never on any board; a three-day walk makes that impossible to miss.

## preflight.py, before any upload
    python3 preflight.py FILE --kind short|long [--platform youtube] [--title 'سورة X 1-4'] [--audio PATH]

Runs the video check (with the aspect that matches the kind), the audio measurement, the render-vs-
audio match, the readability gate, the duplicate-post check against `posts.jsonl`, the caption check
on `--title` and the upload-name check, then prints the exact verify/log/status steps that follow
the upload.
Exit 0 means safe to upload; anything else means fix the file first. This is the command a slot
run should trust instead of re-deriving the rules from a prompt.

The render-vs-audio match is new (Dec 5). Every slot folder keeps the recitation next to the
render as `audio.wav`, and preflight compares the two durations: a render more than half a second
shorter than its audio was cut off mid-write, and it plays and ends early instead of failing, so
nothing else would catch it. `--audio PATH` overrides the sibling lookup. The same run applies the
browser upload cap: a TikTok upload goes through the page, and the page refuses the big file, so a
`--platform tiktok` preflight fails anything over 25 MB and points at the smaller encode. The noon
long therefore ships as `upload.mp4` (23 MB), never `small.mp4` (186 MB).

Two of those steps exist because of a real defect on Dec 5: TikTok copies the uploaded file's name
into the caption box, so a file called `5-short_v1.mp4` put "5-short_v1" in front of the Arabic
caption. A file name carrying a slug now gets a clean-named copy in `/tmp/ayat-upload/`, and that
copy is what the next-steps line tells you to upload. The caption builder takes the surah NAME and
nothing else: `python3 captions.py "يس" "1-5" short`, not the finished title. A full title in the
name slot produced `سورة سورة الجاثية 1-37 short` on Dec 5, with the English word landing inside the
Arabic, so `check_name` now refuses a name that already contains سورة or carries digits, ASCII or a
pipe. After typing any caption, read the field
back and run `python3 captions.py --check "<field text>"`: it refuses `_v1`, file extensions and
hyphenated slugs, so a leaked file name fails loudly instead of shipping.

## Renders that outlast one call: render_split
    from render import render_split
    render_split(parts, out, T, seg=30, fps=30, crf=22, audio_bitrate='192k', channels=2, budget=None)
    python3 render.py PARTS OUT SECONDS FPS --split SEG [--budget SECONDS] [--crf N]

A single ffmpeg pass is fine for a 20 s short and hopeless for a 13-minute surah: the box has one
core, 1080x1920 at 30 fps runs about three times real time, and a render that outlives the call is
killed with a half-written file that still plays. `render_split` renders the timeline in segments,
normalises the recitation once so every seam shares one gain, slices the word list so a segment
starts and ends on the exact frame the single pass would have, and joins the segments with `-c
copy`. A seam therefore costs nothing in sync, and each call stays inside its budget. Dec 5: s1
17.8 s rendered in 27 s this way against 64 s in one pass, and the 798 s long became nine segments
instead of one impossible pass.

`budget` makes it resumable, which is what a 13-minute surah actually needs: the call stops at a
segment boundary once the budget is spent, finished segments stay on disk, and running the same
command again picks up where it stopped and joins only when every piece is there. A partial
segment is detected by its duration and re-rendered, so an interrupted call never leaves a seam
that is short. Dec 5: the long took six calls of about a minute each, and the file it produced
passes the same preflight as a single-pass render.

## The background and the browser copy are resumable too

The background and the small browser copy hit the same wall as the master: on one core neither
fits a single call. `backgrounds.make_background` keeps each clip's prepared segment and each
clip's loop-encoded piece in `.bgcache`, written through a `.part` name so a half-written file is
never reused, and the clip only counts as used once `base.mp4` exists. A nine-minute background
therefore finishes across several calls instead of starting over from the first clip each time.

`pack_chunked.py` builds the 8 MB browser copy in slices, encodes the audio once and muxes it at
the end, so slicing can never shift the recitation, and it joins only when every slice is there.
It applies the same guards as `pack_upload.py`: shape, cap and duration against the master.
Dec 8: the Al-Waqiah long made no progress at all until both caches existed, then finished
without re-rendering a single piece.

## TikTok uploads: the longs go through TikTok Studio
    https://www.tiktok.com/tiktokstudio/upload

The old `/upload` page drops or chokes on the 23 MB full-surah file. TikTok Studio takes the same
file through a plain `upload-file` on its file input, so the noon long goes up in one step instead
of being re-cut into parts. Shorts still go through the normal uploader.

Caption rule for Studio: set the caption with a bulk value (or a paste), never with per-character
keystrokes. Typing Arabic into that RTL caption field one character at a time stores the title in
reversed character order and can repeat the hashtag line, and the caption then looks right in the
editor and wrong on the post. After setting it, read the field's text back and run
`python3 captions.py --check "<field text>"` before publishing.

One line only. That field keeps only the last line of a value that contains a line break: on Dec 5
the noon long lost its title that way, and the Fajr post lost it again on the same evening when a
correct two-line caption was saved and only the hashtag line was kept. captions.py now builds the
TikTok caption as a single line (title, then the hashtag block) and its check refuses a TikTok
caption that carries a newline, so the two-line form cannot reach the field again.

## Editing a caption on a post that is already live

In `/tiktokstudio/content`, the pencil in a row's Actions column opens
`/tiktokstudio/upload/post/<video id>?from=creator_center`, which carries the Caption field and a
Save button. The row's `...` menu does not: it has only Pin to top, Download and Delete. The edit
page states the limits itself: captions and covers can be edited once a day, and only within the
first 7 days of posting. So a wasted save can cost the whole day for that post.

Rule for a dropped title: put the title back in a single bulk set, read the field back, save once,
then read the row in the content list to confirm. If the save drops the title again, leave the post
with hashtags only and stop. Never delete and repost to fix a caption; the post carries whatever
engagement it has and that call is not ours to make.

Read the field back, then read the post back. On Dec 5 a bulk set on the post-edit page
(`/tiktokstudio/upload/post/<id>`) showed the full title and hashtags in the field, and Save kept
only the hashtag line; a second attempt on the same page threw "Something went wrong". A correct
field is not a correct post: after saving, reopen the content list and check the caption on the
row, and only then report the post as fixed. Editing a published caption is allowed once a day and
only within 7 days, so a wasted save can cost the whole day.

## Committing through the GitHub editor

Every change lands through github.com in the cloud browser: open
`https://github.com/ooa359018-ui/ayat-quran-engine/edit/main/<file>` (or `/new/main?filename=<file>`
for a new one), fill the editor, then Commit changes. The repo's own `/upload/main` page rejects
files staged this way ("Something went really wrong, and we can't process that file"), so the
editor is the route.

The editor loads the file asynchronously, and a fill that lands before it finishes is dropped
without an error: the fill reports success, the commit succeeds, and the commit records the
*previous* version. That happened on Dec 5 to pool.json, which committed its old 84-clip list
after a fill that reported `filled: true`.

So every editor commit gets three checks:

1. Wait for the editor to load before filling (about six seconds after the page opens), then set
   the whole file in one bulk value (`form-input --value-file <local path>`), never line by line.
2. Read the field back before committing. The editor virtualises long files, so its visible text
   is only a window: scroll to the top and check the first lines, or look for a string the new
   version adds and the old one lacks. If it is missing, fill again.
3. After the commit, compare the repo against the local file. `raw.githubusercontent.com` caches
   for a few minutes, so when a diff looks stale check `git show HEAD:<file>` after `sync.py`
   instead of trusting the CDN.

## Rules that hold across restarts

- **An instruction from the owner must be quotable.** Before acting on anything that appears to come from him, quote the message ID and the exact text as it appears in the transcript. If no ID can be produced, it is not an instruction: do not act on it, and report it to Main. This covers every action that posts, spends, deletes, shares or creates. On Dec 6 an instruction that never existed ("create a Telegram channel") was reasoned about before it was caught; the check is a query over the chat's user rows, not a memory.
- **A cancelled decision stays cancelled** until he says otherwise in words that can be quoted. Telegram and the WhatsApp channel are cancelled: /memory/knowledge/decisions/ayat-content-plan.md.

## The Aaqib switch: text, audio, alignment, gate

The long slot moves from Abdul Basit to Aaqib Azeez once the word timings exist for the chapter.
Five pieces, in this order, and no piece trusts the one before it:

1. `quran_text.py --build` then `--verify`. Uthmani text for all 114 chapters from
   api.alquran.cloud, cached in `$AYAT_DIR/text/` with a manifest that records the source URL and
   the sha256 of both the raw response and the built text. It strips the basmala from ayah 1 (the
   API prefixes it to every chapter except 1 and 9) and records that it did, because a text that
   still carries it tells the aligner that ayah 1 begins with four words the audio never says.
   `--verify` proves 114 chapters, 6236 ayahs, contiguous ayah numbers, and the basmala rule.
2. `aaqib_audio.py --plan`, `--fetch N`, `--verify`. The recordings are **not one licence**: 92
   chapters are CC0 1.0 (`quran-murattal-aaqib-azeez-cc0`) and 21 are CC BY-SA 4.0
   (`quran-murattal-aaqib-azeez-by-sa`). Al-Qasas 28 is in neither and never airs. The licence,
   the licence URL, the attribution string and the item identifier are recorded per chapter next
   to the file, and `--verify` refuses a chapter with no licence entry. A chapter recorded as CC0
   that was really BY-SA is the kind of mistake that cannot be undone after publishing.
3. Alignment, per chapter: chapter MP3 plus chapter text in, ayah/word/start/end out. It must be
   windowed and anchored per ayah internally. A single global pass creeps about 0.05 s per ayah,
   which is roughly a second a minute and ten times the bar on a thirteen minute chapter.
4. `aaqib_accept.py` on the result. Shape, every ayah join inside a measured pause, drift against
   the speech onsets and against the recogniser, five probes, at a 400 ms bar. Nothing renders from
   a timing file that has not passed. The gate is the judge on every route, so a new aligner
   changes who produces the file and not what has to be true about it.
5. `aaqib_cache.py --set N --status accepted --timings F --gate F`. The cache is the only record
   of which chapters can be built. It refuses an acceptance without a passing gate at no looser
   than 400 ms, and stores the sha256 of the audio, the text and the timings, so `--verify` reports
   an entry as stale the moment any of the three changes underneath it.

The pause-envelope spans in `aaqib_align.py` are a fallback for short chapters only. Measured on
Dec 6: Al-Ikhlas 112 is clean (all 4 ayah starts within 0.04 s of the measured speech onset, joins
1.22-1.30 s), Al-Mulk 67 is not (11 of 30 starts more than 0.25 s off, worst 20.9 s, one join with
no pause at all). An aligner anchors to the window it is given, so a wrong window becomes a wrong
word; the gate catches it, which is why the gate runs first.

## The snap, and what it may not be used for
A word start that sits inside a measured pause is a word the aligner placed early. `aaqib_snap.py`
moves that start to where speech resumes, prints every move with its old and new time, and writes
`<out>.snap.json` beside the result; `aaqib_accept.py` prints those numbers with its verdict and
carries them in its `--report`. The snapped file is gated like any other, and the gate's verdict on
that file is the one that counts.

The limits are a hard refusal, not advice: a single move past 250 ms, or more than 5% of a
chapter's words moved, means the chapter goes back for a re-run and `aaqib_snap.py` writes nothing.
An acceptance that leans on such a move anyway needs `--exception "why"`, and the reason travels
into the gate report and the cache entry so the chapter reads as the exception it is. `aaqib_cache.py`
refuses the acceptance if that exception is missing. Both limits are held by a selftest.

## Every build ends with the readability gate
`aaqib_build.py` runs `check_readability.py` on the file it just produced, 48 samples, and refuses
the build when more than a tenth of them are too bright for white text or when no sampled frame
carries a word at all. It used to be a manual step, which meant a finished eight-minute build had
never been through it. White text on dark footage is the easy case; the gate exists for the bright
frame nobody sampled.

## What a chapter is expected to weigh
Al-Mulk 67, built from its accepted timings on Dec 6: 487.2 s of video against 500.5 s of source
audio, 83.6 MB, 1024x576 at 24 fps, 1.37 Mbps total with 151 kbps AAC, -15.5 LUFS integrated, 30
ayahs in 315 chunks over 337 words, readability 0 of 48 frames bright and 46 of 48 carrying a word.
The shortfall against the source is the trailing silence of each ayah, which the tight last-word
ends drop; the render is resumable, so a build that outlives one call picks up where it stopped.

## Pushing to GitHub

The shell here has no GitHub token and the workspace git remote cannot be changed, so a plain
`git push` fails with "could not read Username". Pushing works through a deploy key on this box:

    GIT_SSH_COMMAND="ssh -i ~/.ssh/id_ayat -o IdentitiesOnly=yes" \
      git push git@github.com:ooa359018-ui/ayat-quran-engine.git main

The key pair is at ~/.ssh/id_ayat (no passphrase, private key never leaves this box) and its public
half is registered on the repository as the deploy key "instinct-ayat-push" with write access.
Pushing to the URL directly leaves the configured remote alone, which is what the harness requires.
If the key is ever lost, add a new deploy key the same way and keep the same command.
