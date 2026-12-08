# Audio rights: what a claim actually is, and what we can move to

Written Dec 7, 2026, after YouTube put a copyright claim on the 05:00 short. This is the record
behind the owner's choice, not a decision: nothing here has been switched, disputed or edited.

## The claim, as Studio reports it

- Video: سورة الرَّحۡمَٰن 5-8 | خير ما تسمع اليوم (https://youtube.com/shorts/sb4eNPHSdQA)
- Claimant: **Injaz Teqani, on behalf of Injaz Digital**
- Matched content: **Ar-Rahman - Abdel Basset Abdel Samad**, type Copyright - Audio, found in
  **0:00-0:21** (the whole video)
- Impact: no impact on reach, not a copyright strike. Studio offers edit or dispute. We did neither.

So the claim is on the **recording**, not on the words and not on our render. A distributor holds
fingerprints for that Abdul Basit release and the matcher found our audio end to end.

## Why "CC0" does not settle it

Two labels we might have leaned on, checked:

- **EveryAyah / QUL** (the verse-by-verse collection most Quran apps use): the mirror's own rights
  file says everyayah.com "publishes no site-wide license", that one set's upstream note reads
  "Recitation license: UNKNOWN", and that the collection is "freely served, widely mirrored, never
  formally licensed". It asks for non-commercial use. That is not a licence to earn on.
  Source: https://huggingface.co/datasets/Quran-Auido/maqra/raw/main/RIGHTS.md
- **Our own CC0 set** (Aaqib Azeez murattal, the one the 92-chapter alignment runs on): the archive
  item says CC0 1.0, creator Aaqib Azeez, but the uploader is a third party and the description says
  the audio was sourced from Wikimedia Commons. On Commons the file declares CC0, "own work", by the
  uploading user, attribution not required. That is a dedication by the uploader, not a grant from a
  label, and it is the same *class* of evidence that just failed for Abdul Basit. It is better
  evidence than a distributor's catalogue, but it is not a guarantee against a fingerprint match.

The only two things that remove the risk are owning the master, or holding a written licence or a
Content ID whitelist from whoever holds the rights.

## The shortlist, cheapest first

1. **License Abdul Basit from the claimant.** Injaz Digital clearly holds and enforces that
   catalogue. A licence (or a whitelist) keeps the brand exactly as it is and turns the claim into a
   permission. Cost: a negotiation, possibly a fee. Pipeline cost: none. This is the only option that
   keeps the reciter and lets the channel earn.
2. **Move the rotation to the Aaqib Azeez CC0 murattal set** already in the pipeline: 92 CC0
   chapters (Al-Qasas 28 is absent from the source set), alignment and gate already built and
   running. Cost: it is a different voice, which is a brand change, so it is the owner's call.
   Pipeline cost: the alignment work we are already doing, then renders from those masters. No
   licence fee. Residual risk: a CC0 dedication can still be challenged, so the claim check runs on
   every upload and the first few go out as the test.
3. **Own the master.** Record or commission a reciter, keep the session files. Zero third-party
   rights and no fingerprint can match it. Cost: a reciter, a studio, and one alignment per chapter
   (our aligner takes any recitation that follows the Uthmani text). Highest cost, cleanest result.
4. **Try other Abdul Basit transfers.** A different transfer of the same recitation may not be in
   the claimant's fingerprint set. Cheapest to try (one upload), no guarantee, and each candidate
   has to be tested by publishing it. This is the experiment for the 10:00 short.

## What a switch costs downstream

- Options 1 and 4 touch nothing in the pipeline: same audio source, same renders.
- Option 2 reuses the alignment work in progress; the cost is renders, not new tooling, and the
  existing Abdul Basit uploads stay up and stay claimed (we do not edit or delete published videos).
- Option 3 costs a recording session, then the same align-and-render path as option 2.

## The 10:00 experiment (option 4), staged Dec 7 06:33

Candidate: **Abdul Basit Mujawwad 128kbps** from everyayah.com, a different performance of the same
reciter in the same Hafs reading. All 78 ayahs of Ar-Rahman are staged at
`/downloads/ayat/audio/basit_mujawwad_055/` (055001.mp3 - 055078.mp3, 19 MB, every file HTTP 200).

Why it is a real second recording and not a re-encode of what we already use: ayah 9 is **17.9 s at
128 kbps** in Mujawwad against **7.7 s at 64 kbps** in the murattal set we publish from, and the two
files hash differently. Mujawwad is the slower, melodic performance, so the matcher sees a different
waveform.

Second candidate if that one is claimed too: **Abdul Basit Murattal 192kbps**, the same murattal
performance at a higher bitrate. It is probably the same master as our 64 kbps set, so it tests only
whether the claim is bitrate-specific - a control, not an escape.

The test: build the 10:00 short from the Mujawwad audio, publish it, then read its claims page with
`verify_post.py --claims-file`. A claim there means the distributor's fingerprint covers the reciter's
whole catalogue and option 4 is dead, which leaves licensing it (option 1), the CC0 Aaqib set
(option 2), or our own master (option 3).

## Decision: stay on Abdul Basit, Dec 7 2026

The owner was asked about the switch to the CC0 Aaqib recording, quoting the recommendation back to
him, and answered **"تمام"** - agreement. So the decision is his, and it is recorded here as he gave it.

- **Stay on Abdul Basit for now.** The channel does not convert to the CC0 recording yet. Every upload
  keeps taking the Injaz claim on the audio; that claim has no reach impact and is not disputed.
- **The trigger is a count, not a date:** thirty aligned chapters of the CC0 set. Thirteen are aligned
  as of Dec 7, so seventeen to go. The daily queue does not switch on a calendar day.
- **Reversible on his word, not a permanent commitment.** He can override at any time, and the thing
  that would move him is hearing the side-by-side once there is enough of the CC0 set to compare.
- Nothing is edited or deleted on the existing uploads either way; published videos stay as published.

This supersedes nothing about the pipeline: the aligner keeps working through the CC0 batch, and the
longs keep rendering from Abdul Basit until the count is met or he says otherwise.
