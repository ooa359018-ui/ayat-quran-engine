# The three files that record the Aaqib batch (Dec 7)

- `joins_check.py CHAPTER [--min 0.5]` measures speech in the gap between two ayahs that no word
  span covers. This is the direct test; distance to the nearest pause stays printed beside it as a
  diagnostic, because a join can land its next word on a real onset and still leave seconds of
  recitation uncovered.
- `AAQIB_VERDICTS.md` is the index: one line per chapter with its state and a link to that
  chapter's `verdict.md` in its Drive folder. The verdict itself lives in Drive so the alignment
  agent and this side read the same file; the index never restates it.
- `AAQIB_ALIGN_SPEC.md` carries the rule the batch runs on, including why unassigned tails at ayah
  ends are recorded and not gated: `build_surah.py` holds the previous word through the gap, so the
  word on screen during a tail is the word still being recited.

A metric that needs reinterpreting every time it fires is a proxy, and a proxy is never a gate.
Quiet rate has never needed reinterpreting, which is why it decides.
