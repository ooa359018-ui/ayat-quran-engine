# Background stock: how to widen it

The owner's target (Dec 11 01:26, sharpened 02:22): 60 days of runway, reached in about two weeks,
by adding long source clips rather than by stretching short ones. Six videos a day, so 60 days is
360 clips that each carry a full-length video.

## The one filter that matters

`MAX_SLOW` is 1.8 (backgrounds.py), so a 54 s video needs 30 s of source. Pexels search accepts a
duration filter in the URL, which is the difference between vetting a random candidate (usually
10-20 s) and vetting one that already qualifies:

    https://www.pexels.com/search/videos/<query>/?min_duration=30&orientation=landscape

Read the slugs off the rendered page with `document.querySelectorAll("a[href*='/video/']")`, keep the
`<words>-<id>` part, prefix each line with `/video/`, save the file and run:

    python3 fetch_pexels.py --import <file>

Then reorder `pool_candidates.json` so the new slugs come first (vet.py takes the first `--limit`),
and vet them on the sheet as usual. Measured Dec 11: 3 queries returned 71 slugs, 44 survived the
token guard, and the first 4 vetted gave 46.7 s, 92.6 s and 35.5 s clips - every one long enough.

Pexels answers a plain HTTP request with a Cloudflare challenge, so discovery runs in the cloud
browser; that is why this is a browser step and not a script.

## Disk

4K downloads were 100-950 MB each. `pool_squeeze.py` re-encodes them to 1280x720 CRF 20 (the inset is
988x534, so the frame is still reduced into the output, never blown up); measured 111.6 MB -> 21.4 MB
with a 2.7 grey-level mean difference at inset size.
