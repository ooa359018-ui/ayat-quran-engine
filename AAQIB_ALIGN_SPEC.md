# Aaqib Azeez: word-timing job spec (for the one-off GPU session)

Goal: word-level timings for Aaqib Azeez's CC0 chapter recordings, in the shape this repo already
consumes, so a chapter drops into the queue with no new pipeline code.

## Inputs we hand over
- The chapter MP3 from Wikimedia Commons (his category: Recitations of the Qur'an by Aaqib Azeez),
  CC0. Example: Chapter 67, Al-Mulk (Murattal), 500.5 s, 8.7 MB.
- The Uthmani text per ayah (Tanzil `quran-uthmani.txt`). Words are the space-separated tokens of
  that file; muqata'at count as one word.
- Optional pre-split ayah spans from `aaqib_align.py`. Treat them as a hint, not truth: they were
  exact on Al-Ikhlas (4 ayahs) but over-split Al-Mulk (47 spans for 30 ayahs), so the aligner must
  be free to place the ayah boundaries itself.

## Output: one JSON file per chapter, quran-align shape
    [
      {"surah": 67, "ayah": 1,
       "segments": [[0, 1, 250, 1180], [1, 2, 1190, 2260], ...],
       "stats": {"insertions": 0, "deletions": 0, "transpositions": 0}},
      ...
    ]

- `segments[i] = [word_start_index, word_end_index, start_msec, end_msec]`: 0-based word indices,
  `word_end_index` exclusive; times in ms from the start of the AYAH audio, not the chapter.
- One entry per ayah, all ayahs of the surah present, sorted.
- Also return the ayah offsets you used (`{"ayah": 1, "start": 0.25, "end": 5.53}`, seconds) so the
  chapter can be cut back into per-ayah files.

## Acceptance, measured before the file is handed back
Surah 67 Al-Mulk, 30 ayahs. Report drift in milliseconds for:
- five word probes: first word of ayah 1, a middle word of ayah 8, of ayah 15, of ayah 22, and the
  last word of ayah 30;
- every one of the 29 ayah joins: the last word's `end_msec` must land inside the measured pause
  before the next ayah starts.
Method: decode 16 kHz mono, 25 ms RMS frames, speech gate at 0.02, pauses over 0.12 s (this is
`aaqib_align.py`; reuse it). Report the actual numbers. The bar is 400 ms; a word that lights up
400 ms late is a failure, not a rounding error. Do not tune the test to pass.

## The job itself (written and ready: `colab_align.py`)
    pip install faster-whisper uroman
    python3 colab_align.py --surah 67 --audio <chapter mp3 or url> --text 67_text.json \
                           --out aaqib_67.json --asr-out aaqib_67_asr.json

Two models, because one is not enough. Whisper large-v3 proposes where speech is and in what order,
and on its own it drifts 0.64 to 1.37 s at ayah joins, which is why it is not the answer. MMS_FA
then places every word inside a window of about 12 s, and the window offset is exact because the
window is cut at a known sample. The job writes the quran-align file, the ayah offsets, and the
recogniser's own word times, then runs the acceptance check below and prints PASS or FAIL before it
exits. On a CPU box, `--selfcheck --asr <whisper words json>` exercises the text handling and the
window plan without a GPU, which is how the first GPU minute is not spent debugging text matching.

## What happens on our side when the file lands
    python3 aaqib_accept.py --timings aaqib_67.json --audio 67.mp3 --text 67_text.json \
                            --asr aaqib_67_asr.json

This must print PASS first. It checks the shape (every ayah once, word indices contiguous and
covering the text, times monotonic and non-overlapping), then every ayah join (the last word's end
must land inside a measured pause, bar 400 ms), then word starts against the measured silences
(fail above 1% of word starts), and prints the recogniser comparison as information. A FAIL file is
not rendered: the numbers go back with the file.

### Why the recogniser comparison removes a per-chapter offset (Dec 7, measured on 036)

The bar is 400 ms on the *residuals*, after this chapter's own median offset against the recogniser
is removed. It is not a wider bar, and it is not tuning a test to pass: without the removal the
check grades the recogniser instead of the alignment.

Measured on Al-Yasin (036, 1187 s, 83 ayahs, 725 words):

- against the recogniser, signed drift median +413 ms and **flat** - a straight line through all
  725 words has 0.007 ms/s of slope, 8 ms across the whole chapter;
- against the audio itself, the same word starts sit +58 ms (median) from the measured speech
  onsets where a word follows a real pause, 84 of 139 inside 200 ms;
- the recogniser's own word times for that chapter are stitched end-to-start (each segment ends
  where the next begins), so they carry segment-level, not word-level, precision: ayah 15 word 7
  is 2.4 s from ours while word 1 is 3.5 s the other way.

A constant offset with no growth is instrument latency, not placement error. So the gate subtracts
the median and keeps the 400 ms bar on what is left, prints the raw numbers beside the residuals so
nothing is hidden, and still fails a file on any residual, any failed join and any word start inside
a silence. The joins and the quiet-word check are physical and were never adjusted.

### The bar is per ayah, not per word (Dec 7, after the first four chapters)

Removing the offset was not enough: on 018, 055, 056 and 036 the residual median is 200-300 ms with a
p95 near 1.5 s, and a per-word 400 ms bar fails all four. The tail is the recogniser itself. Its word
times are stitched end-to-start - each segment ends where the next begins - so inside a single ayah
they disagree with each other by seconds (036 ayah 15: word 1 is 3.5 s one way, word 7 is 2.4 s the
other). A per-word bar against that instrument grades its noise and rejects correct files.

### The gate, final (Dec 7): shape, joins and quiet words

The per-ayah ASR bar above lasted one round. It failed 036, 018, 055 and 056 again, and the numbers
said why: 036's ayahs 12 and 15 came back at +3.5 s and -4.4 s median while the joins on both sides
of them passed, and 055's ayah 64 at -3.8 s with 77 of 77 joins clean. A four-second median inside an
ayah whose boundaries are perfect is the recogniser losing its place in that ayah, not the aligner
drifting. The ASR files were deliberately unchanged in that round, so no re-alignment could have
moved them.

Final gate, decided on the owner's side:

- **shape** - every ayah once, word indices contiguous and covering the text, times monotonic and
  non-overlapping. Any problem fails the chapter.
- **joins** - the last word's end must land inside the measured pause before the next ayah starts,
  400 ms bar. Absolute: any join out fails the chapter, and that join goes back to the aligner.
- **quiet words** - a word start inside a measured silence fails only above **1% of word starts**.
  Two in 725 (0.28%) is the detector catching a breath, not a broken boundary, and it is not worth
  blocking a chapter for.
- **ASR** - reported on every chapter, never gating. The raw numbers, the residual median, p95, max
  and the per-ayah medians all print, with a line saying the comparison is informational because the
  recogniser's word times are unreliable inside an ayah.

Why the split: shape, joins and quiet words are statements about the audio that need no second
opinion. The ASR comparison needs one - it is only as good as the recogniser's word times, and those
are stitched end-to-start. A gate that fails correct files is measuring itself, and this one was
given two rounds to show otherwise.

Under this gate, on the 06:15 refined files: 018 PASS (109/109 joins, quiet 2 of 1579), 055 PASS
(77/77, quiet 0 of 351), 036 FAIL (joins 18->19 and 73->74), 056 FAIL (join 25->26, last word ends
490 ms off a 400 ms bar).

    python3 aaqib_prepare.py --surah 67 --audio 67.mp3 --timings aaqib_67.json
It reads the cut points from `aaqib_67_offsets.json` (written beside the timings) or from `--offsets`.
It must, because the segments are milliseconds from each ayah's own start and say nothing about
where the ayah sits in the chapter. A timings file with no offsets is refused rather than guessed
at: reading the segments as chapter time cut every ayah after the first in the wrong place, and the
segments file still looked right.

## Unassigned tails at ayah ends (Main, Dec 7)

Unassigned speech in a gap is expected at ayah ends where the reciter holds the final madd; the
renderer holds the previous word through the gap, so it is not a defect. Record the longest tail;
do not gate on it.

Why: build_surah.py draws one frame per word and, where the next word starts after the cursor,
holds the previous word's image through the gap (line 210, "hold the previous word through the
gap"). The word on screen during a tail is the word still being recited, which is correct. Both
builds use this path (make_short.py shells out to build_surah.py; the long chain is
build_long.sh -> make_part.py -> build_surah.py + render.py), and there is no ayah-level text mode
and no word-highlight mode anywhere in the repo.

Priority: the coverage tool and the union kernels sit at the bottom of the queue, below the redo
queue. Do not run them on a chapter again unless the render path changes to ayah-level text or
blanking between ayahs.

If the final word's span ever needs to be accurate rather than relying on the renderer's hold, it
is a one-line change in the build - extend the last word span to the next ayah's start - not an
alignment problem. Do not build a second coverage tool for it.

Measured with joins_check.py (repo), threshold 0.5 s of speech in a gap with no word span over it.

## Where the alignment can run (measured Dec 8)

CPU-only alignment is off the table. The alignment side measured Colab's CPU at 3.77 seconds of
compute per second of audio, and at int8 the Arabic comes out visibly degraded, so a CPU run would
be both slower than real time per chapter and worse. Kaggle is the only route, which means the
supply of accepted chapters is exactly as fast as that queue and no faster: 014 running on Dec 8
07:13 with 015, 016, 017 and 019 behind it. Plan the staging and the daily slots around that rate
instead of assuming a burst can be bought with more compute.
