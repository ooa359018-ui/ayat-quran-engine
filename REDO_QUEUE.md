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

The four 036 rows and the 056 row are the same defect class as the two chapters Main named, on
chapters that are also in the daily rotation, so they are queued at the same low priority. Strike
them if that is not what was meant.
