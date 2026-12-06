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

Broken as of Dec 6 on both configs we can use: on config-b the app shell renders (account shows) but
the homefeed sits on "Loading homefeed" and the pin builder never mounts, on `/pin-creation-tool/`
and on the home page alike. config-c is not signed in to Pinterest. Two configs tried, so the slot is
reported failed rather than retried.

## X (@ayat_tilawa)

Blocked on video attach as of Dec 6: the composer's file input only appears when revealed by hand,
and after "Add media" nothing attaches and the dialog closes with no media.

## YouTube (@ayat_tilawa_quran)

Upload from studio.youtube.com home -> Create -> Upload videos. `/videos/upload` and channel-scoped
upload URLs both error. The in-page chunk upload (`chunk_upload.py`) attaches the file. Set title and
description from the caption files, verify with `captions.py --compare`, set "not made for kids",
publish public, then `verify_post.py`.
