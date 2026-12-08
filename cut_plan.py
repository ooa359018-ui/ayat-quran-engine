# The arithmetic that decides what a short-form cut contains, kept in its own module so it can be
# tested without rendering anything and without a chapter tree on disk. make_cut.py imports it.
import os


def plan_cut(spans, cap_mb=25.0, audio_bps=96000, min_video_bps=600000, max_video_bps=3000000,
             target_s=210.0, gap=0.0, headroom=0.97, lead=0.15, trim=0.20):
    """Choose the ayah range and the video bitrate for a short-form cut. Pure: no I/O.

    spans maps ayah number to the seconds in its wav; ayah 0 is the basmala when the tree has it.
    Returns (last_ayah, video_bps, estimate_seconds, limit_seconds).

    The rules it encodes are the ones that decide what ships: the range always starts at ayah 1 so
    the basmala opens the chapter and the builder's refusal applies; it takes whole ayahs only, so
    a cut can never start or stop mid-verse; and the length is whatever the cap allows at the
    bitrate floor, never a video trimmed to fit a number. build_surah trims 0.10 s off the head
    and 0.25 s off the tail of each ayah, so the wav length over-estimates each ayah slightly.

    `gap` is the silence the build puts between ayahs, and it is 0 and stays 0: since Dec 8 the
    format forbids inserted silence between ayahs (FORMAT.md), so the timeline comes from the
    alignment and the reciter's own boundaries. It used to default to 1.0 on the belief that the
    builder inserted one, and the Ar-Rahman cut is the measurement that settled it - 28 ayahs
    planned at 199.4 s with the gap, built at 167.99 s without it, while the no-gap arithmetic
    (172.4 s) lands within 2.6% of the build. `trim` is the head and tail the build keeps around
    each ayah's words: 0.10 s each side since Dec 8, down from a 0.25 s tail that left an
    audible beat between ayahs. The estimate still runs slightly high, which is the
    safe direction for a size cap, and the built timeline's own total is what gets reported.
    """
    if not spans:
        raise ValueError('no ayah durations')
    budget_bits = cap_mb * 1024 * 1024 * 8 * headroom
    limit = min(target_s, budget_bits / (audio_bps + min_video_bps))
    dur = lead
    if 0 in spans:
        dur += max(spans[0] - trim, 0)
    last = 0
    for a in range(1, max(spans) + 2):
        if a not in spans:
            break
        cand = dur + max(spans[a] - trim, 0.05) + (gap if last else 0)
        if cand > limit and last >= 1:
            break
        dur, last = cand, a
    if last < 1:
        last = 1
        dur = lead + max(spans.get(1, 0) - trim, 0.05)
    video_bps = int((budget_bits - audio_bps * dur) / dur)
    video_bps = max(min_video_bps, min(max_video_bps, video_bps // 10000 * 10000))
    return last, video_bps, dur, limit
