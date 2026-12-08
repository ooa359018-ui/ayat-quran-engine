# The video format

The owner set the format. This file records it so it is not re-litigated later: a build either
follows it or it does not ship.

## 1. One background for the whole video

One single background for the whole video. It does not change, cut or switch at any point, from
the first frame to the last. Not per ayah, not per section.

In code: `backgrounds.make_background` picks exactly one clip (`CLIPS_PER_VIDEO = 1`) and
ping-pongs it (forward, then reverse) until it fills the video, so the loop seam lands on itself
and the picture never changes. Asking it for more than one clip raises instead of building a
video that cuts between shots. The clip is still unique to the video: no clip is used twice
across the channel.

It replaced: three clips per short and six per long, cut together and ping-ponged per clip.

## 2. No gaps between ayahs

The recitation runs continuously from one ayah into the next: no pause, no break card, no
silence, no transition beat inserted between them. The ayahs follow each other seamlessly.

In code: `build_surah.py` inserts no silence at all (`GAP` is pinned to 0 and the positional gap
argument that older call sites still pass is ignored). Each ayah keeps 0.10 s of its own tail and
starts 0.10 s before its first word, so consecutive ayahs sit 0.20 s apart, which is the
reciter's own boundary and not a manufactured beat. The last word of an ayah holds on screen
until the next ayah's first word, so the picture never goes blank between ayahs either.

It replaced: a 0.25 s tail plus 0.30 s of inserted silence between ayahs, which is an audible
beat on a video whose text is already continuous.

### Two assemblies, and the tighter one is the default

The same recitation can be assembled two ways, and they do not run the same length:

- **Chapter audio** (the 576 family): one mp3 for the whole surah, so the reciter's own small
  silences between words survive. Measured on Ta-Ha: mean gap between words 0.055 s, total
  1821.98 s.
- **Per-ayah assembly** (the 720 family, built with `--no-basmala` from the per-ayah clips):
  the same words with those small silences collapsed. Measured on the same surah: mean gap
  0.008 s, total 1761.79 s.

It is the same recording, not a faster one: 1275 words in both, ayahs 1-135 in both, the first
word at 0.25 s and the last word the same, and identical mean word duration (1.373 s in both).
The 60.1 s difference on Ta-Ha is entirely the gaps. The per-ayah assembly is therefore the
closer reading of rule 2, so **from Dec 8 2026 the per-ayah assembly is the default for long
builds**, and the owner kept the Ta-Ha 720 build on that basis (Main, Dec 8: "the tighter pacing
is the direction the owner actually asked for").

Two consequences for anyone reading a board:

- A length check compares a render with the audio in its own folder (`prep.py` -> `find_audio`).
  Place a build with its own `audio.wav` / `norm.wav` beside it. Grade the per-ayah build against
  chapter audio and it reads "render is 60.1 s shorter than its audio: truncated, rebuild it",
  which is the wrong reference, not a defect. The Ta-Ha 720 build is correct at 1761.79 s.
- Do not "fix" that by trimming or padding a render to match the other family's audio. The
  numbers above are how you tell the two apart.

## What this means for a build

- `make_short.py` and `make_part.py` both follow the format; there is no per-slot exception.
- A background that cuts, or an ayah separated by inserted silence, is a build defect, not a
  style choice. `selftest.py` fails on both.
- Changing either rule needs the owner's word, not a judgement call from the pipeline.

## 3. No background is ever used twice

No background is ever reused: not across videos, not across sections of the same video, not ever
again. Each video gets a background that has never been used before, and once a background has
appeared in a published video it is retired permanently and never appears in another.

In code:
- `backgrounds.PUBLISHED` (`backgrounds_published.jsonl`) is the record. One line per published
  background: the video, the clip id, the sha256 of the clip's own bytes, and when it went out.
  It is written by `log_post.py` at the moment a post is logged, from the build folder's
  `base_ids.json`, so the record follows the post and not the render.
- The bytes are the identity, not the file name: a clip re-downloaded or renamed still hashes the
  same, so a repeat cannot slip through as a new slug.
- `backgrounds.assert_fresh()` refuses a clip whose id or sha256 appears in the record. It runs in
  `make_background` before anything renders, and again in `prep.py` for every slot, so the
  night-before board blocks a repeat instead of the 05:00 slot discovering it.
- `free_clips()` never offers a published clip, whatever the used registry says.
- There is no pool to cycle through. `pool.json` is a shelf of downloaded, looked-at candidates;
  the generator takes one that has never been published, and when the shelf is empty the build
  stops and asks for new footage (`fetch_pool.py --discover`, a contact sheet, `vet.py`) rather
  than reusing an old one.

It replaced: a pool of clips cycled through at three per short and six per long, with reuse
possible once a clip fell off the registry.

## 4. Every background is the @abo.3aid design

Same background design as the reference account (@abo.3aid, the TikTok the whole channel is
modelled on): cinematic nature behind the recitation. A fresh scene every video, the same look
every time. Not an abstract, not a generated pattern, not a new visual direction.

The repo already carries that design, and the format is that these are the definition of it:
- `backgrounds.GRADE` is applied to every clip, always: brightness down, contrast up, saturation
  0.72, blue lifted slightly, colour temperature 6300. Cool and muted is the house look.
- `backgrounds.TARGET_LUMA` darkens a bright clip until white Arabic text stays readable on it.
- `BANNED_TOKENS` and `MANUAL_DENY` keep cities, people, boats, buildings and anything watched and
  rejected out of the pool. Nature with nobody in it.
- `BRIGHT_SHARE_LIMIT`, `WARM_SHARE_LIMIT` and `GLARE_SHARE_LIMIT` are the measurable half of the
  look, and `framecheck.gate` runs on the pick before a word is drawn on it, with a human look
  recorded per clip.

A new scene is a new clip that passes these gates. It is never a reason to change them.
