# Redo queue (low priority)

Main, Dec 7 11:24: the chapters here stay accepted. Their status is not reopened and this queue
never blocks the 91-chapter batch.

Priority order, highest first: the 91-chapter batch, then the daily slot, then this queue. It runs
when nothing higher is waiting.

A gross join is an ayah end more than 1.5 s from any measured pause, or an ayah start more than
800 ms off its nearest onset. `aaqib_accept.py` prints them by ayah as a `GROSS` line, so a new
chapter surfaces its own entries. A redo that fixes one is noted in that chapter's verdict file as a
corrected gross join; one that does not fix it stays recorded here and the chapter moves on - no
looping.

Why these matter even though the chapters are accepted: the daily long uses a full chapter, so a
misplaced ayah recurs every time that chapter is picked, and a viewer hearing ayah 95 while the text
shows 94 is the error that costs credibility with this audience.

| chapter | join | measured | status | note |
|---|---|---|---|---|
| 018 | 95->96 | start -1281 ms | open | accepted Dec 7, quiet 0.13% |
| 055 | 54->55 | start -1135 ms | open | accepted Dec 7, quiet 0% |
| 055 | 64->65 | start +1590 ms | open | accepted Dec 7, quiet 0% |
| 036 | 11->12 | start +1717 ms | open | same class as the two above; accepted Dec 7, quiet 0.28% |
| 036 | 38->39 | start -2691 ms | open | same class |
| 036 | 73->74 | start +1144 ms | open | same class; this is the no-pause join already named in the verdict |
| 036 | 81->82 | start +1185 ms | open | same class |
| 056 | 3->4 | start -1100 ms | open | same class; accepted Dec 7, quiet 0% |
| 011 | 3->4 | end 1590 ms from the nearest pause | open | accepted Dec 8, quiet 0.10%; verdict measured the tail in the audio, speech level to silence, so it is the reciter's madd and not a detector artefact |
| 011 | 49->50 | end 1737 ms from the nearest pause | open | same class, the largest in this chapter; accepted Dec 8, quiet 0.10% |
| 015 | 17->18 | end 1516 ms from the nearest pause | open | accepted Dec 8, quiet 0.15%; the verdict checked it against the recogniser (aligned end 5.189 s against a recognised 4.889 s, 300 ms apart) and calls it breath and tail, not a misplaced ayah. Row kept because the measurement passes the 1.5 s bar; drop it if Main reads the recogniser agreement as the answer |
| 049 | 9->10 | end 1700 ms from the nearest pause | open | accepted Dec 9, quiet 0.29%; the verdict calls it a drawn-out ending rather than a misplaced ayah (no two ayahs overlap, no implausible duration). Row kept because the measurement passes the 1.5 s bar |
| 050 | 15->16 | end 1515 ms from the nearest pause | open | accepted Dec 9, quiet 0.27%; same reading as 049, kept on the measurement |
| 058 | 16->17 | end 1556 ms from the nearest pause | open | accepted Dec 9, quiet 0.64%; same reading. The chapter's real defect is elsewhere and already excluded (058:4, 058:13) |
| 059 | 17->18 | end 2406 ms from the nearest pause | open | accepted Dec 9, quiet 0.22%; the verdict also names ayah 17 word 7 starting inside the same silence, which is 059:17 and is on the exclusion list |
| 061 | 9->10 | end 4512 ms from the nearest pause | open | accepted Dec 9, quiet 0.00%; the largest end distance recorded so far and the one worth looking at first, since the pause it is measured against (221.20-223.55 s) sits 4.5 s before the end |
| 061 | 13->14 | end 1928 ms from the nearest pause | open | accepted Dec 9, quiet 0.00%; same class as the rest |
| 068 | 36->37 | end 2269 ms from the nearest pause | open | accepted Dec 9, quiet 0.00%; the join itself is 20 ms, so this is a tail measured far from any pause rather than a moved ayah |
| 090 | 9->10 | end 1525 ms from the nearest pause | open | accepted Dec 9, quiet 0.00%; 25 ms past the 1.5 s bar, so it is queued on the measurement and not on a judgement. The verdict reads it as a drawn-out ending: last word ends 65.80 s, the pause it is measured against is 67.33-68.98 s, the next ayah starts 69.05 s, and no two ayahs overlap |

The four 036 rows and the 056 row are the same defect class as the two chapters Main named, on
chapters that are also in the daily rotation, so they are queued at the same low priority. Strike
them if that is not what was meant.

010 (Dec 7, from its verdict.md): the aligner records eight joins where the last word ends 410-1245 ms before the nearest pause opens, and one speech-dense gap, 90->91 at 5.37 s and 68% speech. None of the eight reaches the 1.5 s end bar and no start in it is more than 800 ms off an onset (its onset max is 797 ms), so the chapter adds no row here. The eight are recorded in its verdict, which is where the measurement lives.023 (Dec 8, from its verdict.md): ayah 31 is placed 442.69-443.55 s, overlapping ayah 30 (ends 442.93 s); six words in 0.86 s where the recogniser gives 2.74 s. The verdict names a targeted window redo over ayahs 29-33 with the same kernel as 011. Not run. Until it is, a short or long that includes 023 ayah 31 must not be built (its words would flash past).
| 003 | 158, 159 | words compressed inside real speech (10.8 words/s, 5 words in 0.58 s) | open - requested from the aligner 2026-12-12 | Main 2026-12-12: no exception to the exclusion list and no gap in the recitation, so the chapter can only be built after a corrected alignment; request filed in Drive AyatAlign/003/redo_request.md |
