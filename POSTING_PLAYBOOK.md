# Posting playbook

What actually works on each platform, learned by doing it. Update this when a route changes.

## Reading a page: an empty tree is not a broken site (Main, Dec 9 13:44)

This rule comes before every platform section below, and applies to every site.

An empty accessibility tree, or a tree holding only images, is not evidence that the page failed. It
is evidence of a page still booting. When it happens:

1. Read `document.body.innerText` with execute-js. On Threads that held 1,624 characters of the For
   You feed while the tree held two images.
2. If that is also empty, re-read every few seconds for up to about thirty seconds before calling
   anything unreadable. `readyState: interactive` with an empty tree is the middle of a boot, not
   the end of one.
3. Only then is the page UNREADABLE, and it is said once, with the URL and what the last read
   showed.

What getting this wrong cost: Threads sat "broken" for three days, TikTok Studio was reported blank
all morning on Dec 9, and Instagram was called unreadable at 09:15 while it was publishing fine.

## Judging a background: the loop guard cannot judge a drift (Main, Dec 9 19:15)

`backgrounds.never_repeats` is the loop guard for pool footage, and only for pool footage. It
cannot judge a still-drift, and `backgrounds.drifts_forward` says so in its own docstring: a slow
drift across one large frame makes frames seconds apart look nearly identical on purpose, so the
loop guard reports a repeat that is not there. On a drift-built long the guard returns
`{'ok': False, 'repeat_at_s': (0, 3)}` on a file that travels forward perfectly.

- Pool-clip background: judge with `never_repeats(base.mp4)`; it must print ok True.
- Drift background (`base_ids.json` starts with `drift:`): judge with `drifts_forward` on a 300 s
  slice, because the full-length run needs about 2 GB and this box kills it. Slice with
  `ffmpeg -ss <start> -t 300 -i base.mp4 -c copy /tmp/slice.mp4`, then require ok True, no still
  steps, and every step forward. A short slice can fail the 0.25 x width total-travel floor while
  the full video clears it, so read the steps, not only `ok`.

What getting this wrong cost: at 19:05 on Dec 9 the evening long (surah 17, 2042 s) was pulled from
its slot as "a three-second loop". The real reading was 4 px of forward travel every 30 s with no
still step, and the slot was restored at 19:15. A held slot on a bad reading is the same defect as
a shipped loop, just pointed the other way.

## Threads (@ayattilawa)

**The app does render; the empty tree was the fault (Dec 9 13:43).** On config-c,
https://www.threads.com/ loads signed in as @ayattilawa, but the accessibility tree can come back
with nothing but two images while the app has in fact painted: `document.body.innerText` held 1,624
characters of the For You feed at the same moment, and the profile and a Dec 5 post
(https://www.threads.com/@ayattilawa/post/DgjP194ALTx, 14 views, its video intact) both read
normally. So: wait about ten seconds and read with body innerText before calling the app broken.
Threads was never down; the read was.

Composer: open it from the profile page ("New thread"), then attach the video before typing.

Video attach, two steps, both required:

1. Reveal the file input with JS (make it visible, give it a fixed position), re-read the page, then
   `upload-file` against the "Choose Files" ref.
2. Dispatch `input` and `change` on that input. `upload-file` alone leaves the file on the input and
   the composer shows nothing. After the two events the dialog holds one `<video>`.

Caption, the route that holds:

- `click` the composer textbox ref first, then `form-input --mode keystrokes --value-file <caption>`.
- Use a **single-line** caption. Keystrokes are per character, and a newline risks Enter posting the
  thread before the caption is finished.
- Do **not** use `--mode value`: Threads' editor ends up with the caption twice (measured 170 chars
  for an 85-char caption). Keystrokes without clicking the field first drop the start of the string.

Verify before clicking Post: `innerText.length` of the contenteditable equals the caption length, and
`document.querySelectorAll("video").length` is 1 in the dialog. Then re-read for a fresh Post ref and
click it. The new post appears at the top of the profile as "a few seconds ago".

## Pinterest (@ayat_tilawa)

**The builder works; the entry point was the fault. Found Dec 6 23:55.**

Loading `https://www.pinterest.com/pin-creation-tool/` (or `/`) directly by URL does not mount: the
body renders 26 characters ("Skip to content / Sponsored") and the console shows `Unexpected
hydration error Minified React error #418`. The app never hydrates, so the builder never appears and
the board picker never appears. That is what every failed slot has been seeing.

The same route mounts correctly when it is reached by client-side navigation:

1. Open `https://www.pinterest.com/business/hub/` (this page mounts) and wait for the nav.
2. Click "Create" in the nav, then the **Create Pin** link under Organic (not "Create Pin for ad",
   which is the paid builder).
3. `/pin-creation-tool/` now renders the real builder: "Upload your media ... JPG, PNG up to 20MB ·
   MP4 up to 200MB", Title, Description, Link, Board.
4. `find "File Upload"` and `upload-file` against it; require `consumed_by_page: true`. The page
   shows "Saving...", then a `<video>` preview with "Edit cover".
5. The Board field is already set to تلاوات قرآنية. Fill Title, Description and Link, then Publish.

Never deep-link the builder. Never publish from the paid builder.


## X (@ayat_tilawa)

**Video attach works, Dec 6 23:50, proved end to end short of the Post click.** The composer's file
input is hidden from the accessibility tree, so `find` never returns it; target the "Add media"
button instead.

1. Open https://x.com/compose/post and wait for the dialog to read "Create post".
2. `find --query "Add media"` **on the current page** and use that ref immediately. Refs go stale the
   moment the composer re-renders, and a stale ref is the failure that has been costing us the
   platform: `upload-file` reports `uploaded: true` and sets the bytes on an input the app is not
   watching, so nothing attaches and the report looks like a success. That is a false green.
3. `upload-file` with that ref. Require `consumed_by_page: true` in the result. `null` or a
   `loaded_size` equal to the file with `consumed_by_page: null` means the app did not take it: find
   again and retry, do not proceed.
4. Read the page: the composer must show `progressbar "<file>: Uploading"` and then, when the bar is
   gone, one `<video>` inside the dialog with a non-zero `duration`, plus "Remove <file>" and
   "Tag people". Only then is the media attached.
5. Caption: click the composer textbox, then `form-input` the caption, then re-read for a fresh Post
   ref and click it. Verify the post at x.com/ayat_tilawa before logging it.

**The picker is a trap (Dec 7).** Clicking "Add media" opens a native file picker that renders over
the page and is invisible to the accessibility tree. With it open, Post accepts clicks and does
nothing. The attach still works: `upload-file` on the "Add media" ref reports
`consumed_by_page: true` while the picker is up. So: click Add media, upload, then
`key-press --key escape` to dismiss the picker before clicking Post. Without the escape the composer
sits there looking finished and never posts. Also: `find "Post"` matches the sidebar's Post button
first, so take the Post ref from a `read-page --format ax` of the dialog.

Measured Dec 6: upload of the 2.4 MB 17.8 s short completed from the Egyptian egress in about two
minutes; the dialog held one video, duration 18 s, 1080 px wide, readyState 4, Post enabled. Nothing
was published in that test. The Dec 5 posts on this account were text plus a YouTube link, no video.

**Measured Dec 7, 10:17.** The 18.8 MB / 44.6 s Mujawwad short attached with one `upload-file`
on the Add media ref, and Post went from disabled to enabled 172 s later. A Post button that stays
disabled for two to three minutes is the upload still running, not a failure: poll it and leave the
media alone. Removing and re-attaching to "fix" it cost five minutes on this slot and changed
nothing. No file picker appeared on this run, so no escape was needed before the click.

**Measured Dec 8 04:52, the route that actually posted.** Open https://x.com/compose/post, click the
sidebar "Post" link so the Create post dialog mounts, then `find "Add media"` and `upload-file` the
mp4 against that ref *without clicking it* (no picker, no escape needed). Click the composer field
(a `textarea`, not contenteditable) and `form-input --mode value` with the single-line caption; the
value lands exactly once, so no keystroke workaround is needed. The dialog's Post button stays
disabled while the video uploads, about two minutes for a 10 MB / 17.7 s short; poll it and never
re-attach. The `<video>` element in the dialog shows the local blob with the right duration from the
start, so duration alone does not prove the upload finished - the Post button is the signal. Read the
dialog's own Post button ref from `read-page` and click it; the dialog closes, the URL goes to
/home, and the new status appears at the top of https://x.com/ayat_tilawa within seconds.

## YouTube (@ayat_tilawa_quran)

Upload from studio.youtube.com home -> Create -> Upload videos. `/videos/upload` and channel-scoped
upload URLs both error. The in-page chunk upload (`chunk_upload.py`) attaches the file. Set title and
description from the caption files, verify with `captions.py --compare`, set "not made for kids",
publish public, then `verify_post.py`.

**Then check the claim, every upload.** A copyright claim never shows outside Studio, so oEmbed and
the watch page cannot see one. Open `studio.youtube.com/video/<id>/claims`, `read_page --format text`
into a file, and run:

    python3 verify_post.py --claims-file /tmp/claims.txt

It prints `CLAIMED` with the claimant, the matched content and the range, or `NO CLAIM`, and exits 1
on a claim so a claimed upload cannot read as clean. Dec 7: the 05:00 short came back
`Injaz Teqani on behalf of Injaz Digital | Ar-Rahman - Abdel Basset Abdel Samad | 0:00 - 0:21`,
audio claimed end to end while the source item is labelled CC0. Do not dispute or edit a claimed
video; report the claimant to the owner.

Record the claim on the post, every upload, claimed or clean:

    python3 log_post.py claim --url URL --claimant 'Abdel Basset Abdel Samad' --content "Al-Waqi'ah" \
                              --matched Copyright [--range '0:00-0:45']   # or: --claim none

A claim left alone is honest, and it is the fact that decides whether the channel can ever earn, so
it goes on the post rather than into one report (Main, Dec 8). Publish as soon as the file verifies:
the slot time is a target, not a train, and a verified file is never held back to hit a minute.

## Uploading a file: the app has to say it took it

**One rule, learned three times on Dec 6-7.** The upload call setting bytes on an input is not an
upload. A post exists only when the site itself shows the media: its own progress bar, its own
preview, or the tool's `consumed_by_page: true`. Anything else is a false green, and every platform
below failed once because we trusted our own return value.

- **The ref has to come from the same step as the upload.** Refs are snapshot-scoped. A ref from an
  earlier read points at an element the app has already re-rendered away, and the bytes land on
  something nobody is watching: `uploaded: true`, full byte count, no `consumed_by_page`.
- **X**: `find "Add media"` then upload immediately; require `consumed_by_page: true`, then the
  composer's own progress bar and a `<video>` with a non-zero duration.
- **Instagram**: the input exists and holds the right file (2.37 MB, valid MP4 header), and the app
  still answers "Files must be 1KB or more" because its change handler ran on an empty file list
  before the bytes were set. Re-dispatch `input` and `change` on the live input; the composer then
  advances to Crop. That is the fix, not a workaround: the app must be the one that consumes it.
- **Instagram has a 20-minute ceiling (measured Dec 11 01:53).** The 35:53 Al-Kahf long was refused
  with "File couldn't be uploaded - Videos must be 20 minutes or less. .mp4 is too long." The file
  is fine and YouTube took it; Instagram will not. Do not trim, compress or split the video to fit:
  that changes what the owner asked to publish. Skip Instagram for any long over 20 minutes and say so.
- **Pinterest**: the builder mounts only when reached by client-side navigation (profile, "Create a
  Pin or a board", Pin). Then `find "File Upload"` and upload with the same rules.
- **Facebook (Business Suite)**: the composer mounts when entered through the page's content manager
  (`/latest/posts/published_posts/?asset_id=...`, then "Create post"), but it exposes no file input
  at all, before or after "Add photo/video", and that button opens a native picker the browser cannot
  fill. As of Dec 7 the composer is reachable and the media step is not.

**Also fixed Dec 7, and it applies to every platform at once**: renders no longer fade in from black
(`render.lead_fade()` returns 0). Frame 0 used to be pure black, which made the poster on X, the
default cover on Pinterest and the first frame on Instagram black. Measure it before shipping:
frame 0 brightness should match the rest of the first second, not zero.

## Rotation (Main, Dec 9 13:42)

YouTube and X get every short and every long. Instagram, Threads and Pinterest get the 01:10 and
05:10 shorts only, plus the Friday Al-Kahf long. TikTok is on the probe pause: the 16:00 short only,
and only when Main says so. Snapchat needs the owner's phone, since the web app has no file input
for an existing video. Facebook stays closed by the owner's decision.

## A short must land under 25 MB (Main, Dec 9 22:44)

X's one-step attach refuses a file over 25 MB, and the fallback (building the File inside the page
from base64 chunks) attaches the video but left X's Post button disabled for minutes on Dec 9, so
the short never reached X at all. The browser attach is the only path that works reliably, and it
has a hard 25 MB ceiling.

So the short render must cap its bitrate rather than let the background's detail decide the file
size. s4 on Dec 9 rendered at 5.4 Mbps and came out 36.2 MB; s1 to s3 were 10 to 21 MB and posted to
X without trouble. The cap belongs in render.py where the short's video bitrate is chosen, and
`prep.py` should say so when a short is over 25 MB instead of only flagging the long.

## X: the Post button is blocked by an unfinished upload (Dec 10 01:00)

The 01:00 short went to X on the first try. Attach the 22.5 MB file with the one-step attach on
"Add media", type the caption, and wait for the composer's own progress bar to clear. At 60 percent
the Post button's aria-disabled read "true"; once the bar was gone it read null, and the click
posted. The Dec 9 failures clicked Post at 60-90 seconds while the bar was still running, then
closed the composer. Never click Post while the bar is visible, and never close the composer on a
disabled button that is still uploading.

## Threads and Pinterest rules after Dec 10 01:07 (Main, Dec 10 01:11)

**Threads: one attempt per slot, judged only by the profile grid.** Open the composer, attach, type,
click Post once, then reload https://www.threads.com/@ayattilawa and look for the new post in the
grid. If the composer closes and nothing appears, stop for that slot, log it, and move on. Never
spend three attempts on it again. After two consecutive slots with the silent close, write the list
of what differs between the Dec 5 posts that landed and the attempts that did not, instead of
retrying.

**Pinterest is out of the rotation until the session is back (Main, Dec 10 01:11).** config-c is
logged out and config-b never hydrates, so a retry is not a step problem. Skip Pinterest in every
slot, and keep each short's YouTube link recorded in `pins_pending.jsonl` so the pins can be
backfilled in one go once it works. Signing back in is a daytime job on config-c: confirm the
profile grid renders before calling it fixed, and stop to ask Main if it needs a password or a
verification code from the owner. Do not change the slot wakes for any of this; the skipping is
inside the slot.

## Threads: text posts land, video posts do not submit (corrected Dec 10 05:12)

The earlier "composer closes and nothing publishes" note was wrong about the 01:00 short. That post
is live as a text-only post: https://www.threads.com/@ayattilawa/post/DgvuZlggOOS (4h, 31 views).
The 01:00 read of the profile missed it and the post was reported as failed; it was not.

What is true, measured at the 05:00 short: with a video attached, the caption goes into the editor
(`document.execCommand("insertText")` lands where `form-input` keystrokes do not), the Post button
reads `aria-disabled: null`, one click does nothing, and the dialog stays open with the text still
in it. Nothing appears on the profile. Both posts that did land on this account are text-only.

The profile page also shows a "Finish your profile" checklist (Add bio, Create thread, Follow 10
profiles) and "0 followers" above the feed even when posts exist. Reading only that block makes the
account look empty; scroll past it, or read the `/post/` links, before judging the grid.

Do not attempt a video post on Threads at all. Main's decision (Dec 10 05:12): Threads gets the
caption plus the YouTube link as a text post, every slot including both Al-Kahf parts, one attempt
per slot, judged by the profile grid. That replaces the earlier video route.

## Pinterest: both configs failed on Dec 10 (Dec 10 01:10)

config-c is logged out: /ayattilawa redirected to /?show_error=true with "Log in / Sign up".
config-b never hydrates: the home page and the profile render 26 to 41 characters of body text
("Skip to content Sponsored"). Two configs were tried, so the site was left for the night.

## Git push: use SSH (Dec 10 05:11)

The HTTPS remote has no credential in the sandbox and `git push` fails with "could not read
Username for 'https://github.com'". The repo has an SSH deploy key at `~/.ssh/id_ayat`, which
authenticates. Push with:

    GIT_SSH_COMMAND="ssh -i $HOME/.ssh/id_ayat -o StrictHostKeyChecking=no" \
      git push git@github.com:ooa359018-ui/ayat-quran-engine.git HEAD:main

The remote itself is managed by setup and cannot be changed from the shell.

## Duplicate checks: a reused slot folder (Dec 10 08:01)

`log_post.py check --file` matched on the path alone, and slot folders are rebuilt in place: on
Dec 10 `/downloads/ayat/surah56/s2/short_s2.mp4` held الواقعة 6-11, while the Dec 8 row for the same
path held 57-62. The check therefore called a brand-new file "already posted" and would have held
the noon slot for nothing. Pass the title with the path — both now have to match:

    python3 log_post.py check --platform youtube --file <path> --title "$(cat <title file>)"

`aired.py` is the guard for ayah ranges and it folds Arabic harakat before comparing, because a
Dec 8 title written "الوَاقِعَةِ 1-5" slipped past the plain substring test and Al-Waqi'ah 1-5 went
out twice (Q6svMGZnYXI, then noCurU7zzIw). It also matches the surah name as a whole word: the
rotation has single-letter names (ق، ص) and "ص" sits inside "القصص". `python3 aired.py --selftest`
runs the regression pair and must exit 0.

## Instagram: ten seconds to prove the create screen works (Main, Dec 11 05:38)

Instagram posted normally at 01:15 Dec 11 and then the create screen stopped mounting on config-c four
hours later, so this is a change on Instagram's side, not a broken setting here.

- Open instagram.com, click the sidebar `New post`. If no `input[type=file]` that accepts video exists
  within ten seconds, stop, record it and report once.
- Retry policy (Main, Dec 11 05:39): one attempt at the 12:00 slot and one at the 16:00 slot on Dec 11,
  then nothing until the next day. If any attempt mounts the create screen, Instagram is back to normal
  and the retry policy ends there. Every other slot skips Instagram for the rest of Dec 11.
- config-c is the only config signed in to @ayattilawa: config-b shows the logged-out landing page
  (checked Dec 11 05:39) and config-h is not signed in either. There is no second signed-in route to
  fall back on, and signing in is not something this engine does on its own.
- What the failure looks like when it happens: the sidebar `New post` link is present and `click`
  returns clicked, but no `[role=dialog]` appears and the page has no file input at all;
  `/create/select/` serves an unrelated profile page; a second tab opens at `about:blank`. The feed
  itself reads normally, so it is not a blank-boot and not a block page.

## YouTube publishes run on config-c while config-h is signed out of Google (Main, Dec 11 05:47)

config-h lost its Google session: at 05:40 Dec 11 studio.youtube.com and youtube.com both landed on the
account chooser with ooa359018@gmail.com shown as "Signed out", and the engine does not sign in to Google.
config-c still holds the channel session (05:42: studio opened on /channel/UCDNQYPjg4ybHK4UMO9qMEww and
the comments inbox read normally), so YouTube publishing and the comments pass run there.

Hard stop: if an identity check, passkey prompt or any confirmation/verification screen appears, stop,
take a screenshot, send it to Main, and do not try to complete it.

## Kahf: one upload, three announcements (Main, Dec 11 08:00)

Re-uploading the same file to YouTube is what YouTube names as a reason to limit channel features, and it
has a spam policy on repetition. So Al-Kahf airs on YouTube once and the other airing times announce that
link instead.

- The single upload for Dec 11 is https://youtu.be/XQBq88T7FjU (01:47). Do not upload the file again today.
- At 13:30 and 20:00 post the announcement text from `/downloads/ayat/captions/2026-12-11_kahf_announce_*.txt`
  to X and Threads, and to the YouTube Community tab if the channel offers one (it needs 500 subscribers).
- Log each announcement in posts.jsonl with kind `text` and the announcement's own URL.
- Main answers the owner in the morning and replies before 13:30; until then nothing uploads.
