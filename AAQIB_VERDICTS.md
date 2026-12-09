# Aaqib verdicts - index

The verdict itself lives in the chapter's Drive folder as `verdict.md`, so the alignment agent and
this side read the same file. This page is the index only: one line per chapter, its state, and
where to read the rest. Do not copy the content here; two copies drift.

## The gate (Main, Dec 7, final)

Who owns what (Main, Dec 7): the Kaggle alignment agent runs the gate and writes the verdict files, because it holds the chapter on disk. This side reads the verdict and records it; it does not re-gate a chapter that already has one. If a verdict looks wrong, it goes to Main to arbitrate rather than becoming a second number on a board.

A chapter is accepted when both hold: quiet-word rate under 1%, and no gross join left unfixed.
Shape must be clean. Distance-to-pause stays a diagnostic.

**The quiet bar is not an acceptance rule for highlighting (Main, Dec 9 07:22).** The quiet words the
gate counts and the words that highlight over dead air are the same population, so passing the 1%
bar never proved a chapter's ayahs were safe to highlight. A chapter is accepted on shape and on no
gross join left unfixed; the quiet rate stays recorded as a diagnostic. Where this file or a verdict
still says the gate is "quiet under 1%", that line is describing a screen, not the bar that decides
acceptance. What protects the output is `excluded_ranges.json`: a chapter can pass everything and
still carry ayahs that must never be highlighted, and those ayahs are the rows in that file. The
list, not the quiet rate, is the protection. 071 is the worked example: accepted at 1.33% quiet
because 071:5 is excluded.

A row may also carry `scope: "shorts"`, which refuses a short and leaves a full-surah or long build
alone (Main, Dec 9, for 091). 091 is the worked example of that half: 091:3, 091:5 and 091:7 are
excluded from shorts only, so the full chapter stays buildable while no short can highlight a word
that sits over silence. The file holds 44 entries across 27 chapters.

Unassigned speech in a gap is NOT a gate. It is expected at ayah ends where the reciter holds the
final madd; `build_surah.py` draws one frame per word and holds the previous word through the gap
(line 210), so the word on screen during a tail is the word still being recited. Record the
longest tail; do not gate on it, and do not run a coverage tool for it unless the render path
changes to ayah-level text or blanking. Measured with `joins_check.py <chapter> [--min 0.5]`.

## Chapters

| chapter | state | quiet | longest unassigned tail | verdict |
|---------|-------|-------|------------------------|---------|
| 003 | ACCEPTED (Main, Dec 7) | 0.144% | 2.23 s (135->136), per the canonical file | https://drive.google.com/file/d/1mWS-ZtbucLb77q9M_adumxLxXZRFtzSF/view |
| 004 | ACCEPTED (Main, Dec 7) | 0.294% | 1.95 s (51->52), per the canonical file | https://drive.google.com/file/d/1K5zBRTYWckzkLpyQn1Eixh0Gwz6RRfNI/view |
| 018 | accepted (Main) | 0.13% | 1.75 s (14->15) | Drive folder 018 |
| 036 | accepted on a recorded exception | 0.28% | 7.28 s across five runs (72->73) | Drive folder 036 |
| 055 | accepted (Main) | 0% | 2.25 s (54->55) | Drive folder 055 |
| 056 | accepted on a recorded exception | 0% | not re-measured with joins_check | Drive folder 056 |
| 010 | accepted (its verdict: quiet in the bar, shape clean, joins 100/108) | 0.11% | eight joins with 410-1245 ms of tail before the pause; longest speech-dense gap 90->91, 5.37 s at 68% | Drive folder 010 |
| 011 | accepted (its verdict: quiet in the bar, shape clean, joins 107/122; the gate's own FAIL line comes from onset and ASR, which the settled rule treats as diagnostics) | 0.10% | fifteen joins with 430-1737 ms of tail before the pause, longest 49->50 at 1737 ms; largest speech-dense gap in the set so far 51->52, 9.86 s at 82%, which the verdict says is a targeted 51-52 re-alignment if the cut cannot hold it | Drive folder 011 |
| 009 | accepted (its verdict: quiet in the bar, shape clean, joins 119/128; FAIL line from onset and ASR diagnostics only) | 0.16% | nine joins with 416-915 ms of tail before the pause, none near the gross bar; two tails measured in the audio, the 104->105 one a trailing breath 5 dB under speech but 20 dB over its pause; largest speech-dense gap 118->119, 4.78 s at 75% | Drive folder 009 |
| 012 | accepted (its verdict: quiet in the bar, shape clean, joins 102/110) | 0.11% | seven joins with 495-1317 ms of tail before the pause, none gross; the eighth flagged join, 8->9, abuts at a 0 ms gap because the reciter runs ayah 8 into ayah 9 with no pause, measured as speech and called correct by the verdict; no speech-dense gap over 60%, the cleanest chapter in the set on that measure | Drive folder 012 |
| 002 | accepted (its verdict: quiet in the bar, shape clean, joins 223/285) | 0.34% | 17 flagged joins, all the held-madd tail; longest 1->2 at 3.93 s, next 4->5 at 1.94 s | [Drive folder 002](https://drive.google.com/drive/folders/1rIIaPyvF0tP2J_HviTodF2L3LvIC_5JB) |
| 005 | accepted (its verdict: quiet in the bar, shape clean, joins 100/119) | 0.29% | twelve end-side tails, longest 111->112 at 2.24 s; one 13.66 s gap at 25->26 is in the recording, not the placement | [Drive folder 005](https://drive.google.com/drive/folders/1TxnOw3QeIQEV-eD16WZrgjhbzyOwtByo) |
| 008 | accepted (its verdict: quiet in the bar, shape clean, joins 71/74) | 0.57% | eight end-side tails, longest 3->4 at 6.51 s, then 6->7 at 4.24 s and 29->30 at 3.93 s; the ninth flag is a start +1120 ms | [Drive folder 008](https://drive.google.com/drive/folders/1AJn5yQY6TnBkKsiTwAGu1Jsl3vIi6otp) |
| 001 | accepted on the aligner's list (Dec 8); its folder holds the timings but no verdict.md | not in my copy | not in my copy | [Drive folder 001](https://drive.google.com/drive/folders/13kvUObt7Id0BeozYC9H95lISzdPXUOuk) |
| 006 | accepted (its verdict: quiet in the bar, shape clean, joins 135/164) | 0.16% | eight end-side tails, longest 4->5 at 3.56 s, then 44->45 at 2.80 s; three start-side flags, largest 24->25 at +5255 ms | [Drive folder 006](https://drive.google.com/drive/folders/1Gbl7ZhKyPH6wqUBg8Zn8XEw4oe6avjXC) |
| 007 | accepted (its verdict: quiet in the bar, shape clean, joins 194/205, 94.6% the highest so far) | 0.45% | 22 end-side tails, mostly 1.8-3.4 s, longest 3->4 at 3.54 s then 166->167 at 3.41 s; the 1->2 gap is 7.66 s at 83% | [Drive folder 007](https://drive.google.com/drive/folders/14rmpMLKNI4yQket5NQ22O7AqInYAspnp) |
| 013 | accepted on the aligner's list (Dec 8); its verdict text is not in this side's copy of the folder | not in my copy | not in my copy | [Drive folder 013](https://drive.google.com/drive/folders/1A_S_PCCxD3g6kBM2erd9TKSLvlx28YyN) |
| 014 | accepted (its verdict: quiet in the bar, shape clean, joins 40/51) | 0.36% | eleven joins over the bar, all with a real 1.8-4.9 s pause, the next ayah starting within 0.4 s of the pause end and the previous word ending 0.5-2.0 s before it; probes: ayah 1 first word +1.20 s, ayah 8 +1138 ms, ayah 52 last word -1.58 s, the same chapter-edge behaviour as 001 | [Drive folder 014](https://drive.google.com/drive/folders/1L9fxGEwTP42E9IfQaeCcxPVqD-WlNvhk) |
| 020 | accepted (its verdict: quiet in the bar, shape clean, joins 123/134, 91.8%) | 0.07% | eleven flagged joins; ten are the last word ending 400-670 ms short of the pause before the next ayah, and the one that needed a check, 126->127, is a 0 ms contiguous boundary that matches the recogniser within 44 ms, so no redo | [Drive folder 020](https://drive.google.com/drive/folders/1eTvyYBWiYtC7_WFb62HXuuSADfXuAgKG) |
| 021 | accepted (its verdict: quiet 6 of 1169 word starts inside a measured silence, 0.51%, under the 1% bar but the highest rate accepted so far; shape clean; joins 89/111, 80.2%) | 0.51% | the 6 quiet words are spread across the chapter (ayahs 46, 51, 73 twice, 86, 97), each a word running across a breath inside a 2-3 s silence, not a structural fault; of the 22 flagged joins the three that needed a check are 18->19 (0 ms gap, boundary placed about 1.2 s late against the recogniser, a span difference and not an ayah in the wrong place), 8->9 (81 ms contiguous boundary, the shape already accepted on 014, 015, 017 and 020) and 10->11 (5123 ms gap, the recitation's own breath with the next ayah starting inside a 2.8 s pause); onset p95 525 ms, max 783 ms; the kernel's summary line prints FAIL on the old join-count rule, which is not the rule that decides. No redo row | [Drive folder 021](https://drive.google.com/drive/folders/1owcew5eyhGYchmRjavuHWY7FzD6L86UN) |
| 016 | accepted (its verdict, Dec 8: shape clean, joins 108/127, 85.0%) | 0.05% | not restated here; see the verdict | Drive folder https://drive.google.com/drive/folders/1fZZrdm_eIf3yZdQ0_tZQL3LNTh9kExha |
| 019 | accepted (its verdict, Dec 8: shape clean, joins 72/97, 74.2%) | 0.31% | not restated here; see the verdict | Drive folder https://drive.google.com/drive/folders/1scmDQ0B9uorWqGZNsdM80Ib5aqAE_bZM |
| 022 | accepted (its verdict, Dec 8 21:22: shape clean, 4 quiet words of 1274 spread across the chapter, joins 65/77, 84.4%) | 0.31% | see the verdict | Drive folder https://drive.google.com/drive/folders/1L3RrWuFuz4KUrMz3hViNqnLa53iGF1jy |
| 023 | accepted with one known defect (its verdict, Dec 8 21:47: shape clean, joins 111/117, 94.9%; ayah 31 is compressed into 0.86 s, overlapping ayah 30 by 0.24 s, so its word highlighting is unusable until a window redo over ayahs 29-33) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1OqntJKAm3e2TYM2KvFpT-8KqPJtISU-9 |
| 015 | accepted (its verdict: quiet in the bar, shape clean, joins 96/98, 98.0%) | 0.15% | two flagged joins: 17->18 ends 1516 ms from the nearest pause, but the recogniser puts the same end within 300 ms (5.189 s aligned against 4.889 s), so it is breath and tail below the pause threshold and not a misplaced ayah; 60->61 is a 20 ms contiguous boundary pressed against speech, the same shape as 014 and 020. One redo row queued for 17->18 because its end passes the 1.5 s bar on the measurement, with the verdict's own reading recorded there | [Drive folder 015](https://drive.google.com/drive/folders/1cnMJ-29x2m18UOkRR5vHJmdcrQGTeDbJ) |
| 017 | accepted (its verdict: quiet none of 1556 word starts sit inside a measured silence, shape clean, joins 106/110, 96.4%) | 0.00% | four flagged joins, each the last word ending 400-675 ms short of a long 2-3.8 s pause with the next ayah starting inside it (42->43 675 ms, 66->67 411 ms, 104->105 401 ms, 109->110 418 ms), none near the 1.5 s bar; onset p95 491 ms, max 798 ms, 14 over 400 ms; the kernel's summary line prints FAIL on the old join-count rule, which is not the rule that decides. No redo row | [Drive folder 017](https://drive.google.com/drive/folders/1Fk5tjuE-bt4EQkeCFmuS_2CO35xYRqK-) |
| 067 | unconfirmed: not on the aligner's accepted list, so not accepted here, even though it was built and aired | - | - | no Drive folder |
| 024 | accepted (its verdict, Dec 9 00:18: shape clean, 3 quiet words of 1316, joins 47/63, 74.6%) | 0.23% | see the verdict | Drive folder https://drive.google.com/drive/folders/1DNgbuZfBDY6JtiwsWHvJha1JUXQmtGW8 |
| 025 | accepted (its verdict, Dec 8 22:12: shape clean, no quiet words of 893, joins 50/76, 65.8%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1lABi6IpTCJL0Bvlj29evnMCOGpMEbxzJ |
| 026 | accepted (its verdict, Dec 9 00:43: shape clean, no quiet words of 1318, joins 220/226, 97.3%, the highest so far) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1qltFRu3mUpGa4uMohxdqNP48g1WGIYZy |
| 027 | accepted (its verdict, Dec 8 22:52: shape clean, no quiet words of 1151, joins 73/92, 79.3%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1PMRos8m0NZdv9rUTouC0hSI4jH9aVqaY |
| 029 | accepted (its verdict, Dec 8 23:02: shape clean, no quiet words of 976, joins 56/68, 82.4%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1cBPhRxD2n32GsVyNBGEQ0M8GmZSpvZFp |
| 030 | accepted (its verdict, Dec 9 00:18: shape clean, 1 quiet word of 817, joins 47/59, 79.7%) | 0.12% | see the verdict | Drive folder https://drive.google.com/drive/folders/15IMFdJeQ4K_xF8haL4ZYqjMj8A1SJ0HS |
| 031 | accepted with one small boundary defect (its verdict, Dec 8 23:52: shape clean apart from one offset warning, 2 quiet words of 546, joins 24/33, 72.7%; ayah 33's first word starts 233 ms before ayah 32's last word ends, so it lights up a quarter second early, no ayah compressed, and the verdict says it does not need the exclusion treatment) | 0.37% | see the verdict | Drive folder https://drive.google.com/drive/folders/1dLCZxZ9lpAAEJK6mcqk-e8y5KCngvx7C |
| 032 | accepted (its verdict, Dec 9 00:18: shape clean, no quiet words of 372, joins 23/29, 79.3%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1g6PAnD5qD9lhW0hkldcNllMiIKLjDdzW |
| 034 | accepted with one boundary defect (its verdict, Dec 9 01:08: shape clean apart from one offset warning, 3 quiet words of 883, joins 32/53, 60.4%; ayah 40's first word starts 636 ms before ayah 39's last word ends, 570 ms overlap, no ayah compressed; the verdict says this is the same class as 031 and does not need the exclusion treatment) | 0.34% | see the verdict | Drive folder https://drive.google.com/drive/folders/1wYcK2ftS4xoB_kidLRJ-xhjBKFid4Glv |
| 074 | accepted with one small boundary defect (its verdict, Dec 9 07:01: shape clean apart from one offset warning, no quiet words of 255, joins 44/55, 80.0%; ayah 35 begins 180 ms before ayah 34 ends at a run-on join, both ayahs present once and in order, no other pair overlaps) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/15kekwXq89esqyc7BYglD4w6iA_Vy5wW- |
| 107 | accepted (its verdict, Dec 9 07:01: shape clean, no quiet words of 25, joins 5/6, 83.3%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1yq5t5ZZAoaFs2lLIQtGAqrYTeRx_mnPM |
| 108 | accepted (its verdict, Dec 9 07:01: shape clean, no quiet words of 10, joins 2/2, 100%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1dQBOqTUjmiHfr1_tMDnK7uObArurKxOZ |
| 109 | accepted (its verdict, Dec 9 07:02: shape clean, no quiet words of 26, joins 4/5, 80.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1vOYK8GWUKmmEZAWq64i9epnad_R7zkTa |
| 110 | accepted (its verdict, Dec 9 07:02: shape clean, no quiet words of 19, joins 1/2, 50.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1sB6nCBI1uEbY7VmMqRcTaupr5Yebv_nv |
| 112 | accepted (its verdict, Dec 9 07:04: shape clean, no quiet words of 15, joins 3/3, 100%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1dXza89U6CJoYrEgoIP4XyqX6gXX1MX2j |
| 113 | accepted (its verdict, Dec 9 07:04: shape clean, no quiet words of 23, joins 2/4, 50.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1PFVpGEGBfvs6lnrGPLL66647Vpq618IP |
| 033 | accepted (its verdict, Dec 9 1:59:09 AM: shape clean, 4 quiet words of 1287, joins 41/72, 56.9%) | 0.31% | see the verdict | Drive folder https://drive.google.com/drive/folders/1kQnjKBuMtkFj8VYERTzDCmoVGRYCdVYc |
| 035 | accepted (its verdict, Dec 9 1:33:21 AM: shape clean, 1 quiet word of 775) | 0.13% | see the verdict | Drive folder https://drive.google.com/drive/folders/1CuZSi6zgGcyvZJAUAIH-fBdsXHDYM9rA |
| 037 | accepted (its verdict, Dec 9 1:59:16 AM: shape clean, 2 quiet words of 861, joins 159/181, 87.8%) | 0.23% | see the verdict | Drive folder https://drive.google.com/drive/folders/10HNsGEih4LfnfOrWZ8HiWm95UQ3gBWg9 |
| 038 | accepted (its verdict, Dec 9 1:59:23 AM: shape clean, 4 quiet words of 733, joins 80/87, 92.0%) | 0.55% | see the verdict | Drive folder https://drive.google.com/drive/folders/1qNf7lVrKn8CmvMPlaRAYsP1rJWjdxRSZ |
| 039 | accepted (its verdict, Dec 9 2:23:50 AM: shape clean, 8 quiet words of 1172) | 0.68% | see the verdict | Drive folder https://drive.google.com/drive/folders/1vr0Fho5qfo9brV0H9K1iPoZLSSB003UQ |
| 040 | accepted (its verdict, Dec 9 2:49:10 AM: shape clean, 6 quiet words of 1219, joins 77/84, 91.7%) | 0.49% | see the verdict | Drive folder https://drive.google.com/drive/folders/1B_VN0P3GH2XcA2Doy0cmC82liGYbcaVp |
| 041 | accepted (its verdict, Dec 9 2:49:17 AM: shape clean, no quiet words of 794, joins 49/53, 92.5%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1B6dUCIivtFfKszRNYvdWpujG5Gyc9f0_ |
| 042 | accepted (its verdict, Dec 9 2:49:23 AM: shape clean, 1 quiet word of 860, joins 44/52, 84.6%) | 0.12% | see the verdict | Drive folder https://drive.google.com/drive/folders/1YYjkFEw8DFWV6vFhN_EM0pmmZTDsrdnk |
| 044 | accepted (its verdict, Dec 9 3:15:27 AM: shape clean, 1 quiet word of 346, joins 55/58, 94.8%) | 0.29% | see the verdict | Drive folder https://drive.google.com/drive/folders/1MwmERQMi9JwXQY4GBxfLRVuviR2sE5YJ |
| 045 | accepted (its verdict, Dec 9 3:39:21 AM: shape clean, no quiet words of 488, joins 31/36, 86.1%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1SFW74pXrUDhDJBxvYWBC6-ZW-a7LxLyG |
| 046 | accepted (its verdict, Dec 9 4:04:45 AM: shape clean, no quiet words of 643, joins 31/34, 91.2%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/13gqpjJyPNUSkkR-IyPO1pIEjxYRwaR5Z |
| 047 | accepted (its verdict, Dec 9 4:04:52 AM: shape clean, 1 quiet word of 539, joins 36/37, 97.3%) | 0.19% | see the verdict | Drive folder https://drive.google.com/drive/folders/1UTzpPVpqFnWvBnkmhbrDiDCp88ykUC8J |
| 048 | accepted (its verdict, Dec 9 4:04:59 AM: shape clean, 1 quiet word of 560, joins 14/28, 50.0%) | 0.18% | see the verdict | Drive folder https://drive.google.com/drive/folders/1cETMsk75r6fuUpXO0pnf2n4VGWle2G5o |
| 049 | accepted (its verdict, Dec 9 4:05:06 AM: shape clean, 1 quiet word of 347, joins 16/17, 94.1%) | 0.29% | see the verdict | Drive folder https://drive.google.com/drive/folders/1EBSiRf9YXsODkNB02WY2RW0cPnpqAaNK |
| 050 | accepted (its verdict, Dec 9 4:05:13 AM: shape clean, 1 quiet word of 373, joins 42/44, 95.5%) | 0.27% | see the verdict | Drive folder https://drive.google.com/drive/folders/18VD8JQFPhOYtfr1BvWZOxkJBJI0iOW2z |
| 051 | accepted (its verdict, Dec 9 4:55:05 AM: shape clean, no quiet words of 360, joins 57/59, 96.6%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1g8D4FAI_iCUbfE_ZYVyCeffiA4ZD68fu |
| 053 | accepted (its verdict, Dec 9 4:29:33 AM: shape clean, 1 quiet word of 360, joins 36/61, 59.0%) | 0.28% | see the verdict | Drive folder https://drive.google.com/drive/folders/1g1vDihheBz8OGqpsMBZKSOKeEvs1LDq7 |
| 054 | accepted (its verdict, Dec 9 4:55:12 AM: shape clean, 1 quiet word of 342, joins 53/54, 98.1%; the verdict names ayah 19, which is on the exclusion list) | 0.29% | see the verdict | Drive folder https://drive.google.com/drive/folders/1xeAGTM1xWt6Jwv6IcuW1OmQtxVC_Ekte |
| 057 | accepted (its verdict, Dec 9 4:55:20 AM: shape clean, no quiet words of 574, joins 26/28, 92.9%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/11cSmJgNpLnAOpEAph0C04lHjIHVhQ8wb |
| 058 | accepted (its verdict, Dec 9 5:20:24 AM: shape clean, 3 quiet words of 472, joins 18/21, 85.7%; its three quiet words are the 058:4 and 058:13 pause placements, now on the exclusion list) | 0.64% | see the verdict | Drive folder https://drive.google.com/drive/folders/1FY8kk7A-1tu0CSIlnjk_VP_7pVgPuHP- |
| 059 | accepted (its verdict, Dec 9 5:20:31 AM: shape clean, 1 quiet word of 445, joins 17/23, 73.9%) | 0.22% | see the verdict | Drive folder https://drive.google.com/drive/folders/1S9OrdNLbYKWIGpn0jBAEI394o6Q2DS7a |
| 060 | accepted (its verdict, Dec 9 5:45:43 AM: shape clean, no quiet words of 348, joins 9/12, 75.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1lKlNMrO4EzQXhcGyxO4zGY26K3yseLK- |
| 061 | accepted (its verdict, Dec 9 5:45:50 AM: shape clean, no quiet words of 221, joins 9/13, 69.2%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1kZWnwLvGvkypziFo0lK0yI6DBrPx_ewQ |
| 062 | accepted (its verdict, Dec 9 5:20:38 AM: shape clean, no quiet words of 175, joins 8/10, 80.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1Unk44oZNrlwjM0DAZHvJl5Jb5rjNBBXZ |
| 065 | accepted (its verdict, Dec 9 5:45:57 AM: shape clean, no quiet words of 287, joins 1/11, 9.1%; joins 1/11 is the lowest in the set, reported as a diagnostic rather than a failure) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1dvGQPGr0jB7ifyeeHi5UQ6OSXKcCjk3c |
| 066 | accepted (its verdict, Dec 9 6:10:33 AM: shape clean, no quiet words of 249, joins 10/11, 90.9%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1jgDf2T0zMDP0JH2I35ujXS6vEZ9m9R4z |
| 068 | accepted (its verdict, Dec 9 6:10:46 AM: shape clean, no quiet words of 300, joins 49/51, 96.1%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/13Nt2p1JuDs97s1qfLJZkCjIREpOxgKAT |
| 069 | accepted (its verdict, Dec 9 6:10:53 AM: shape clean, no quiet words of 258, joins 45/51, 88.2%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1HloxJASzjfsMtPN_CPGkxV7K8VA6eixZ |
| 071 | accepted (its verdict, Dec 9 6:11:00 AM: shape clean, 3 quiet words of 226, joins 27/27, 100.0%; accepted at 1.33% quiet, which is a screen and not the acceptance bar (Main, Dec 9), and its three quiet words are 071:5, now on the exclusion list) | 1.33% | see the verdict | Drive folder https://drive.google.com/drive/folders/10GWdgt0QY25I0XukNs8NEglpc3RgByrt |
| 072 | accepted (its verdict, Dec 9 6:14:39 AM: shape clean, no quiet words of 285, joins 27/27, 100.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1r70LlnFCVHwMwpSMWpJUtQnFtJ6Zv8R7 |
| 073 | accepted (its verdict, Dec 9 6:35:47 AM: shape clean, no quiet words of 199, joins 5/19, 26.3%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1G49ByVdGVKtz0nJXdKzlNvRKAdANUfBU |
| 077 | accepted (its verdict, Dec 9 6:35:55 AM: shape clean, no quiet words of 181, joins 39/49, 79.6%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/104ZVS1h0ZRBVX9tv_LpbqrB136Wks1by |
| 083 | accepted (its verdict, Dec 9 6:36:01 AM: shape clean, no quiet words of 169, joins 30/35, 85.7%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1HIo1v1c5O3TlgTPvOA3Ifjs7RF8h4-Pb |
| 106 | accepted (its verdict, Dec 9 6:36:08 AM: shape clean, no quiet words of 17, joins 3/3, 100.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1e3MFNKTwqbcZ_-aQM8CRozsNukjyt70b |
| 084 | accepted (its verdict, Dec 9 7:27:35 AM: shape clean, no quiet words of 107, joins 15/24, 62.5%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1vPCJmwvRXTqYM6SjciPlqFSuISJ5qYcL |
| 086 | accepted (its verdict, Dec 9 7:27:43 AM: shape clean, no quiet words of 61, joins 14/16, 87.5%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1H8QZN7_WTGxyq1rAVXpbX3ZiC3wXb6-I |
| 087 | accepted (its verdict, Dec 9 7:27:49 AM: shape clean, no quiet words of 72, joins 11/18, 61.1%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1kPBWUyb5DeOXhrwR_goTFZKibNBJN11H |
| 088 | accepted (its verdict, Dec 9 7:51:56 AM: shape clean, no quiet words of 92, joins 23/25, 92.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1Q4UP6t0UAi5YxUtu9PQv1VlV_-KakHzs |
| 089 | accepted (its verdict, Dec 9 7:52:03 AM: shape clean, no quiet words of 137, joins 24/29, 82.8%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1Ja5eBenGwwUTiNs-BBYJtEFRM685K5vl |
| 090 | accepted (its verdict, Dec 9 7:52:10 AM: shape clean, no quiet words of 82, joins 17/19, 89.5%; one flagged join, 9->10, has its last word end 1525 ms from the nearest pause, 25 ms past the 1.5 s gross bar, so it goes on the redo queue with the verdict's own reading (a drawn-out ending, no overlap, no implausible ayah)) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/13nhvMfVU95ikYTW8rRJle_1lnyLRb09g |
| 091 | accepted (its verdict, Dec 9 8:08:05 AM: shape clean, 3 quiet words of 54, joins 3/14, 21.4%; its three quiet words are 091:3:2, 091:5:2 and 091:7:2, word starts inside a measured silence, and Main ruled on Dec 9 that ayahs 3, 5 and 7 go on the exclusion list as shorts-only entries, so 091 is still buildable as a full surah and no short may include those three ayahs) | 5.56% | see the verdict | Drive folder https://drive.google.com/drive/folders/1YH8g8yEjuTMyynxrIaqXT3snEV6mtW7w |
| 092 | accepted (its verdict, Dec 9 7:52:23 AM: shape clean, no quiet words of 71, joins 11/20, 55.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1JKl2sspkBmXjuwdEDwgxxJ7_90r4Pe_g |
| 094 | accepted (its verdict, Dec 9 8:10:41 AM: shape clean, no quiet words of 27, joins 7/7, 100.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1M0ERvdFaSii7AMVkRA_2NEHWw3g9JVcj |
| 103 | accepted (its verdict, Dec 9 8:10:48 AM: shape clean, no quiet words of 14, joins 1/2, 50.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1QfhGz_410Q4nbAowx3WQoQMqQrLHNwG- |
| 104 | accepted (its verdict, Dec 9 8:10:56 AM: shape clean, no quiet words of 33, joins 8/8, 100.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1qmag714kxz6Q9KmlDzZMjO8rsV3i0Ogb |
| 105 | accepted (its verdict, Dec 9 8:11:02 AM: shape clean, no quiet words of 23, joins 4/4, 100.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1c2il-0dMOvin1pfiniGxANtejJnb-AUo |
| 111 | accepted (its verdict, Dec 9 7:27:21 AM: shape clean, no quiet words of 23, joins 3/4, 75.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1ozGvgxw7-5ClbwnY9f0qEOPClBlGUnEE |
| 114 | accepted (its verdict, Dec 9 7:27:28 AM: shape clean, no quiet words of 20, joins 5/5, 100.0%) | 0.00% | see the verdict | Drive folder https://drive.google.com/drive/folders/1KFqBk-VVawirdUJgTVA_2G3VXJXM_vc3 |

002, 005 and 008 were accepted on Dec 7 and their verdicts were downloaded and filed, but never
added to this index until Dec 8, which is why the aligner's count of accepted chapters ran ahead of
this page. 013 was accepted on the alignment side on Dec 8; its verdict.md is not in the copy of the
folder this side sees, so the row carries the state and no numbers, and nothing is invented to fill
the gap. 067 was built and aired before the handoff but is not on the accepted list, so it is recorded as unconfirmed rather than accepted. Read the accepted list on the alignment side as the authority for
state, and this page as the index of what was read and recorded.

The canonical files name the tails confirmed by direct measurement (three in 003, two in 004).
A 0.5 s threshold run of `joins_check.py` lists more joins carrying a shorter tail - 14 in 003 and
13 in 004 - which is a difference of threshold, not of finding. Tails do not gate, so the index
takes the canonical numbers and the wider count stays in the measurement, not the verdict.

003 and 004 were WAITING for one round while a second targeted redo came back byte-identical.
Main accepted both on quiet rate, clean shape and starts on onsets, with the tails recorded as a
measured property of the span data rather than a defect. No further redos on either.

The coverage tool and the union kernels are at the bottom of the queue, below the redo queue.
