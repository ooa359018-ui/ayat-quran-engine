# Decisions

## 2026-12-11 TikTok runs from config-c in every slot

- **Decided:** the owner, Dec 11 12:33 (via Main): "تيك توك يستمر من كونفيج سي في كل السلوتات."
- **Why it came up:** two TikTok posts from the Cairo network read 367 and 106 views after sitting at 0 from
  the US network. TikTok only gets reach from an Egyptian IP, and config-c is the Egyptian route.
- **What it settles:** every daily slot posts its short to TikTok from config-c, in addition to YouTube and X
  (and Instagram where it is routed). No other config posts TikTok: config-h carries the fruit channel's
  account and config-b's login is not Ayat's.
- **Not reopened:** the three-day measurement run continues; it was about reach, not about whether to post.

## 2026-12-11 The reciter stays Abdul Basit and claims are never disputed

- **Decided:** the owner, Dec 11 12:33 (via Main): "الصوت يفضل عبد الباسط زي ما هو، ومفيش أي تغيير فيه ولا
  اعتراض على المطالبات."
- **What it settles:** the audio on every video is Abdul Basit Abdul Samad's recitation, unchanged, and the
  YouTube Content ID claims that come with it (Injaz Teqani on behalf of Injaz Digital, audio) are recorded as
  fact and left alone. No dispute, no swap to a different recitation, no re-upload to dodge a claim.
- **Not reopened:** the reciter, the claims, or whether the claims affect reach (they do not; the claim page
  says no impact and Shorts are explicitly unaffected).

## 2026-12-11 HOLD: the second and third Kahf uploads are stopped - one YouTube upload, the times become announcements

- **Decided:** the owner, Dec 11 08:00 (via Main): "قف على رفعة الكهف التانية لحد ما أرد عليك." Reason: YouTube
  treats re-uploading the same content as a reason to limit channel features, and it has a spam policy on
  repetition. The first upload passed without a warning; that is not evidence the second and third will.
- **What it settles:** Al-Kahf goes to YouTube once. The three airing times stop being three uploads and
  become announcements of the same link on X, Threads and Community. The single upload is the 01:47 one:
  https://youtu.be/XQBq88T7FjU (already on X at 01:47 and Threads at 01:50).
- **Held:** the 12:50 airing (#2) and the 20:00 airing (#3) do not upload. Their wakes carry the announcement
  text instead. Nothing is deleted and no published video is touched.
- **Announcement text:** `/downloads/ayat/captions/2026-12-11_kahf_announce_x.txt`,
  `_threads.txt`, `_community.txt`. The YouTube Community tab needs 500 subscribers; if it is not offered,
  say so rather than hunting for it.
- **Open:** Main asks the owner in the morning and answers before 13:30. Until that answer arrives, no Kahf
  upload happens.

## 2026-12-11 YouTube publishes move to config-c while config-h is signed out of Google

- **Decided:** the owner, Dec 11 05:47 (via Main): "أيوه انشر من كونفيج سي. لو ظهر تحقق هوية أو أي شاشة
  تأكيد، قف على طول وابعتلي صورة الشاشة، ومتحاولش تخلصها بنفسك."
- **What it settles:** YouTube Studio on config-h lost its Google session (05:40: studio.youtube.com and
  youtube.com both land on the account chooser with ooa359018@gmail.com shown as "Signed out"). Publishing
  runs from config-c instead, which still holds the channel session (verified 05:42 on
  /channel/UCDNQYPjg4ybHK4UMO9qMEww). This replaces the "YouTube publishes run on config-h" line for as long
  as config-h stays signed out.
- **Hard stop:** if an identity check, passkey prompt or any confirmation/verification screen appears, stop,
  screenshot it and send it to Main. Do not try to complete it. This is the same rule as the "Verify it's
  you" check at Visibility: never attempted.
- **In the code/docs:** `POSTING_PLAYBOOK.md` carries the route and the hard stop; every slot wake (12:00,
  16:00, 20:00, 22:00, 01:00, 05:00 and the 12:50 Kahf) names config-c and the hard stop in its prompt.

Choices the owner made, written down so they are not opened again. Newest first. Every entry names
who decided, when, and what it settles; a decision that only one person can make does not belong
here as an inference.

## 2026-12-11 Instagram never takes the long - it refuses anything over 20 minutes

- **Decided:** the owner, Dec 11 01:54 (via Main), after Instagram refused the complete Al-Kahf with
  "File couldn't be uploaded - Videos must be 20 minutes or less. .mp4 is too long."
- **What it settles:** the long (35:53) does not go to Instagram at all. It is never trimmed,
  compressed or split to fit: the video is what the owner asked to publish. The long airs on
  YouTube, X and Threads only, and Instagram keeps the 01:00 and 05:00 shorts.
- **In the code:** `status.py` no longer expects Instagram for a long slot, so the board cannot
  report a missing Instagram post that is never coming. `POSTING_PLAYBOOK.md` records the ceiling so
  no later wake spends an upload learning it again.

## 2026-12-11 Friday Al-Kahf — the whole chapter, three times, never in parts

- **Decided:** the owner, Dec 11 01:18-01:19 (via Main).
- **What it settles:** on Fridays Surat Al-Kahf airs complete at 10:00, 13:30 and 20:00, each airing
  the full chapter from the same complete file (`/downloads/ayat/surah18/full/upload.mp4`).
  Splitting the chapter into parts is forbidden from now on.
- **What came down because of it:** the split part 1 (Kahf 1-33, published Dec 10 22:14-22:24) was
  deleted from YouTube, X, Threads and Instagram at his instruction, and each deletion was checked
  on the post itself rather than in code: the YouTube watch page no longer plays, X says the page
  does not exist, the Threads URL falls back to the profile, Instagram says the page is not
  available. `log_post.py remove` records each one in `posts.jsonl`.
- **Not reopened:** whether the chapter is split, the airing times, or which file. If YouTube
  refuses a repeat upload or warns about the same video, the engine reports exactly what the screen
  said and stops; it does not trim, re-encode or retitle to get around it.

## 2026-12-11 20:00 long — Al-Kahf, the whole chapter, as it is

- **Decided:** the owner, Dec 10 23:41 (via Main). Written down at his request: "سجّل القرار ده في
  اللوج عشان ميتفتحش تاني."
- **What it settles:** the Friday 20:00 long is Al-Kahf complete (18:1-110, 2202 s). It airs as
  itself, unchanged, with the captions already written for it — no rewrite, no re-cut.
- **Why it came up:** the same recitation also appears as the day's Kahf parts (10:00 and 13:30),
  and the no-repeat rule refuses a build whose ayahs are already on the day. The owner's rule is
  that a Friday carries the full chapter; the long being the full chapter is the point, not a
  repeat. The build names this decision on the command line (`AYAT_REPEAT_OK`), so the exception is
  recorded in `build.json` instead of being silently granted.
- **Not reopened:** the chapter, the range, the captions, or whether the long runs at all.

## 2026-12-12 16:20 - tonight's long swapped off Al-Isra
Main (16:17): Al-Isra already aired as a full surah on Dec 9 (https://youtu.be/NULb5z3LCKI), so the 20:00 long cannot be Al-Isra again.
SUPERSEDED at 16:20 by Main: the long stays **Al-Isra (surah 17)**. His rule: repeating a full surah across different days is the smaller harm than repeating the same ayahs inside one day, and today's shorts are all Ta-Ha. Plan restored to surah17, الإسراء long captions restored.
(First attempt, withdrawn: Ta-Ha (surah 20) full, /downloads/ayat/surah20/full/upload.mp4, 1761.8 s, 1280x720, never aired as a full surah. Plan for 2026-12-12 now points `long` at surah20 and the long captions were rebuilt for طه (`captions.py --write-day --day=2026-12-12 --name=طه --ayahs=1-135 --prefix=long`).
Caveat recorded for Main: today's three shorts are also from Ta-Ha, so the day carries Ta-Ha ayahs and a Ta-Ha full.
Standing constraint found while looking: of the 92 CC0 chapters, the ones at or over 10 minutes that have NOT aired as a full surah are now only Al-Baqarah (145 min), Aal-Imran (92 min) and An-Nisa (92 min). Tomorrow's Al-Hadid (aired Dec 8) has no ready replacement; that decision is with Main.

## 2026-12-12 16:24 - tomorrow's long, and Aal-Imran queued for a redo
Main (16:22): no exception to the exclusion list and no gap in the recitation. So Aal-Imran cannot be built while 3:158 and 3:159 carry `every` rows.
Tomorrow's long therefore goes to the OLDEST already-aired chapter over 10 minutes: **Ya-Sin (surah 36, 13.3 min)**, which aired 2026-12-02 and is the oldest qualifying one (Ar-Rahman, also Dec 2, is 9.5 min and under the bar). Plan 2026-12-13 now points long at surah36 and the long captions are the يس ones.
Redo requested for chapter 003 in Drive `AyatAlign/003/redo_request.md` and recorded in REDO_QUEUE.md; when corrected timings land, 003 comes off the exclusion list and becomes buildable.
Caption bug fixed in the same pass: the hook `تلاوة بصوت خالد` was in captions.py's rotation and would have put "بصوت خالد" on an Abdul Basit upload. Removed.

## 2026-12-12 evening: long-video freshness
A repeat of a published full chapter or exact asset is not a fallback. A long needs a chapter not previously published in full on this channel, a fresh render, an unused background, and the existing duration/quality gates. The earlier December 12–15 selections Al-Isra, Ya-Sin, Al-Hadid and Al-Hijr are withdrawn, as is the Al-Jathiyah proposal. Do not edit or delete those published videos. The Dec 12 20:00 replacement is the Ta-Ha 14–16 short; it must never air again at 22:00. Al-Furqan is a new build in progress, not a scheduled post.
