# Posting playbook

What actually works on each platform, learned by doing it. Update this when a route changes.

## Threads (@ayattilawa)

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

Measured Dec 6: upload of the 2.4 MB 17.8 s short completed from the Egyptian egress in about two
minutes; the dialog held one video, duration 18 s, 1080 px wide, readyState 4, Post enabled. Nothing
was published in that test. The Dec 5 posts on this account were text plus a YouTube link, no video.


## YouTube (@ayat_tilawa_quran)

Upload from studio.youtube.com home -> Create -> Upload videos. `/videos/upload` and channel-scoped
upload URLs both error. The in-page chunk upload (`chunk_upload.py`) attaches the file. Set title and
description from the caption files, verify with `captions.py --compare`, set "not made for kids",
publish public, then `verify_post.py`.
