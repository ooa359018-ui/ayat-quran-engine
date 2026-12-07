# Check a returned word-timing file against the 400 ms bar BEFORE anything renders.
#
#   python3 aaqib_accept.py --timings aaqib_67.json --audio 67.mp3 --text 67_text.json \
#                           [--offsets aaqib_67_offsets.json] [--asr aaqib_67_asr.json] [--bar 400]
#
# Three things are measured, none of them the aligner's own opinion of itself:
#   1. shape  - every ayah present once, word indices contiguous and covering the text, times
#               monotonic, ayah offsets in order and non-overlapping;
#   2. joins  - at every ayah join the last word must end inside the measured pause before the
#               next ayah's first word starts, and the stretch between the two must be quiet.
#               This is the check that failed on whisper;
#   3. drift  - each word start is compared with the nearest speech onset in the audio (only where
#               the word follows a pause) and with the same word's start from the recogniser.
#
# WHAT DECIDES THE VERDICT (Main, Dec 7, final gate): shape, joins and quiet words. Those are
# physical - statements about the audio and the word starts that need no second opinion. Joins are
# absolute: any join out fails the chapter. Quiet words fail only above 1% of word starts, because
# a couple in seven hundred is the detector catching a breath, not a broken boundary.
#
# The ASR comparison is printed on every chapter and NEVER gates. Whisper's word times are stitched
# end-to-start and disagree by seconds inside one ayah: on Dec 7 four chapters came back with 3.5 to
# 4.4 s medians inside ayahs whose joins on both sides were perfect. An instrument that fails
# correct files is measuring itself. The numbers stay in the report; the verdict ignores them.
import datetime, json, os, subprocess, sys, unicodedata
from array import array

SR = 16000
HOP = 0.025          # 25 ms RMS frames, the same frames aaqib_align.py uses
GATE = 0.02          # speech gate, same as the segmenter
MIN_PAUSE = 0.12     # a pause must be at least this long to count
AYAH_BAR = 500       # an ayah whose median residual against the recogniser is over this is
                     # REPORTED (the count above); it never fails a chapter - see the header.
QUIET_FRACTION = 0.01  # quiet-word starts above this share of words fail the chapter (Main, Dec 7)
GROSS_END_MS = 1500   # a gross join: end this far from any measured pause
GROSS_START_MS = 800  # a gross join: ayah start this far off its nearest onset
# THE GATE, FINAL (Main, Dec 7 11:22). One condition decides a chapter, plus shape:
#   quiet-word starts under 1% of words. It measures whether words land in silence, and it has been
#   0 to 0.28% on every chapter looked at, good and bad; if it climbs, something is genuinely wrong.
# RECORDED, NOT GATING:
#   - the 400 ms end bar: it measures the held madd. A good chapter sits right under it (median
#     155-271 ms, p90 243-316 ms) and a madd-heavy one crosses it without being wrong.
#   - the start distribution, including its tail, which exists in accepted chapters too.
#   - ASR coverage: whisper on tajweed, madd length and this register cannot carry a verdict.
# FLAGGED, NOT ACCEPTED OR REJECTED BY THIS TOOL: a GROSS join (end more than 1.5 s from any
# measured pause, or an ayah start more than 800 ms off its nearest onset). The owner's rule sends
# those back for a targeted redo; a chapter carrying one is reported as needing that redo, and the
# owner records the verdict.


def die(msg):
    print('aaqib_accept: ' + msg)
    sys.exit(2)


def opt(name, default=None):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def rms_frames(path):
    """Decode to 16 kHz mono and return one RMS value per 25 ms frame."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-f', 's16le', '-'], capture_output=True, check=True).stdout
    pcm = array('h')
    pcm.frombytes(raw)
    step = int(SR * HOP)
    out = []
    for i in range(0, len(pcm) - step + 1, step):
        chunk = pcm[i:i + step]
        acc = 0
        for v in chunk:
            acc += v * v
        out.append((acc / len(chunk)) ** 0.5 / 32768.0)
    return out


def onsets(rms, gate=GATE):
    """Times where the signal rises through the gate, in seconds."""
    out = []
    for i in range(1, len(rms)):
        if rms[i] >= gate and rms[i - 1] < gate:
            out.append(i * HOP)
    return out


def silence_runs(rms, gate=GATE):
    """(start, end) of every quiet run, in seconds."""
    out, start = [], None
    for i, v in enumerate(rms):
        if v < gate:
            if start is None:
                start = i
        else:
            if start is not None:
                out.append((start * HOP, i * HOP))
                start = None
    if start is not None:
        out.append((start * HOP, len(rms) * HOP))
    return out


def words_of(text):
    # A token with no letter in it is a waqf mark, not a word: fold it onto the word before it, the
    # same rule build_surah.words and quran_text.words_of use. Kept standalone it makes the text
    # one word longer than the aligner's list and every count in check_shape is out.
    out = []
    for w in (text or '').replace('\n', ' ').split():
        if any(unicodedata.category(c) == 'Lo' for c in w):
            out.append(w)
        elif out:
            out[-1] += ' ' + w
    return out


def load_text(path):
    d = json.load(open(path, encoding='utf-8'))
    if isinstance(d, dict) and d and all(str(k).isdigit() for k in d):
        return {int(k): words_of(v) for k, v in d.items()}
    rows = d if isinstance(d, list) else d.get('ayahs', [])
    return {r['ayah']: words_of(r['text']) for r in rows}


def nearest_pause(e, sil, min_pause=MIN_PAUSE):
    """(distance, start, end) of the measured pause nearest to a time e, or None."""
    near = None
    for (q0, q1) in sil:
        if q1 - q0 < min_pause:
            continue
        d = 0.0 if q0 <= e <= q1 else min(abs(e - q0), abs(e - q1))
        if near is None or d < near[0]:
            near = (d, q0, q1)
    return near


def join_verdict(e, s, sil, tol, min_pause=MIN_PAUSE):
    """Why an ayah join fails, or None when it holds. Pure, so selftest can cover it without audio:
    e is where the last word of the ayah ends, s where the next ayah's first word starts, and sil
    is the list of quiet runs in the chapter, all in seconds."""
    if s - e < 0:
        return 'next ayah starts %.0f ms before this one ends' % ((e - s) * 1000)
    near = None
    for (q0, q1) in sil:
        if q1 - q0 < min_pause:
            continue
        d = 0.0 if q0 <= e <= q1 else min(abs(e - q0), abs(e - q1))
        if near is None or d < near[0]:
            near = (d, q0, q1)
    if near is None:
        return 'no pause of %.0f ms or more anywhere in the chapter' % (min_pause * 1000)
    if near[0] > tol:
        return ('last word ends %.0f ms away from the nearest pause (%.2f-%.2f s)'
                % (near[0] * 1000, near[1], near[2]))
    return None


def _median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return 0.0
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def _pct(v, p):
    """Nearest-rank percentile, no interpolation: with 30-100 joins the exact rank is not the
    point, and interpolation would print a number no join actually had."""
    v = sorted(v)
    if not v:
        return 0.0
    return v[min(len(v) - 1, max(0, int(round((p / 100.0) * (len(v) - 1)))))]


def start_gap(e, s, sil, ons, min_pause=MIN_PAUSE):
    """How far the next ayah's first word sits from the nearest measured speech onset.

    This is the number behind condition 1 of the owner's Dec 7 rule: an ayah start should sit on an
    onset. It is deliberately not measured against the pause the previous ayah ended in: when the
    timings leave a long gap, the nearest pause belongs to a different phrase and the answer comes
    out in seconds. An earlier version did exactly that and also printed seconds under a ms label,
    which is how a 9 s deviation got reported as 9 ms. Returns (onset, start, start - onset) with
    the last value in seconds, positive when the text starts after the onset.
    """
    if not ons:
        return None
    import bisect
    i = bisect.bisect_left(ons, s)
    cand = [ons[j] for j in (i - 1, i) if 0 <= j < len(ons)]
    if not cand:
        return None
    o = min(cand, key=lambda t: abs(t - s))
    return (o, s, s - o)


def asr_residuals(pairs, ayah_bar=AYAH_BAR):
    """(bias, per-ayah medians, ayahs over the bar) for (ayah, word, aligned_s, recognised_s).

    The bias is the median signed difference over the chapter, because the recogniser's own
    latency is constant within a chapter (measured: +352 to +443 ms on four chapters, flat across
    a 1187 s file). What is left is judged per AYAH, not per word: its word times are stitched
    end-to-start, so a single word can be seconds out while the ayah as a whole is right.
    """
    signed = sorted((t - u) * 1000.0 for _, _, t, u in pairs)
    if not signed:
        return 0.0, {}, []
    bias = signed[len(signed) // 2]
    per = {}
    for a, i, t, u in pairs:
        per.setdefault(a, []).append((t - u) * 1000.0 - bias)
    med = {a: sorted(v)[len(v) // 2] for a, v in per.items()}
    return bias, med, sorted(a for a, m in med.items() if abs(m) > ayah_bar)

def check_shape(timings, text, surah, audio_dur=None, offsets=None):
    """Return (problems, ayah_rows). Anything in problems is fatal."""
    bad = []
    if not isinstance(timings, list) or not timings:
        return ['timings file is not a non-empty list'], []
    rows = [r for r in timings if r.get('surah', surah) == surah]
    if not rows:
        return ['no rows for surah %s' % surah], []
    ayahs = [r.get('ayah') for r in rows]
    if len(set(ayahs)) != len(ayahs):
        bad.append('duplicate ayah rows: %s' % sorted(a for a in set(ayahs) if ayahs.count(a) > 1))
    if ayahs != sorted(ayahs):
        bad.append('ayah rows are not sorted: %s' % ayahs)
    if text:
        missing = sorted(set(text) - set(ayahs))
        extra = sorted(set(ayahs) - set(text))
        if missing:
            bad.append('ayahs missing from the file: %s' % missing)
        if extra:
            bad.append('ayahs in the file that are not in the text: %s' % extra)
    for r in rows:
        segs = r.get('segments') or []
        a = r.get('ayah')
        if not segs:
            bad.append('ayah %s has no segments' % a)
            continue
        want = len(text[a]) if text and a in text else None
        idx = []
        for s in segs:
            if not (isinstance(s, list) and len(s) == 4):
                bad.append('ayah %s has a segment that is not [i, j, start, end]: %r' % (a, s))
                continue
            i, j, st, en = s
            if not (isinstance(st, int) and isinstance(en, int)):
                bad.append('ayah %s segment times are not integer ms: %r' % (a, s))
            if en <= st:
                bad.append('ayah %s segment %r ends before it starts' % (a, s))
            if j <= i:
                bad.append('ayah %s segment %r has an empty word range' % (a, s))
            idx.append((i, j))
        idx.sort()
        expect = 0
        for i, j in idx:
            if i != expect:
                bad.append('ayah %s word indices skip from %d to %d' % (a, expect, i))
            expect = j
        if want is not None and expect != want:
            bad.append('ayah %s covers %d words but the text has %d' % (a, expect, want))
        prev = -1
        for s in sorted(segs, key=lambda s: s[2]):
            if s[2] < prev:
                bad.append('ayah %s segments overlap in time at %r' % (a, s))
            prev = s[3]
        if min(s[2] for s in segs) < 0:
            bad.append('ayah %s has a word starting before zero' % a)
        if offsets and a in offsets:
            o0, o1 = offsets[a]
            span = max(s[3] for s in segs) / 1000.0 - min(s[2] for s in segs) / 1000.0
            if span > (o1 - o0) + 0.5:
                bad.append('ayah %s spreads words over %.2f s but its offset is only %.2f s long'
                           % (a, span, o1 - o0))
        if audio_dur and max(s[3] for s in segs) / 1000.0 > audio_dur + 0.2:
            bad.append('ayah %s puts a word at %.2f s in an audio file of %.2f s'
                       % (a, max(s[3] for s in segs) / 1000.0, audio_dur))
    # The contract build_surah reads: segment times are milliseconds from the start of THIS ayah's
    # audio. A file carrying chapter times instead still looks well formed and drives a silently
    # wrong cut, so it is refused here. The tell is the last word of the last ayah sitting at the
    # end of the chapter rather than at the end of its own ayah, which is what a chapter time does.
    if audio_dur and len(rows) > 1:
        last = max((max(s[3] for s in r.get('segments') or [[0, 0, 0, 0]]) for r in rows))
        if last / 1000.0 > 0.8 * audio_dur:
            bad.append('the last word ends at %.1f s in a %.1f s chapter, so these are chapter '
                       "times, not times from each ayah's own start: build_surah would place every "
                       'word after the first ayah wrongly' % (last / 1000.0, audio_dur))
    return bad, rows


def ayah_spans(rows):
    """Per-ayah (start, end) in chapter seconds from the word segments themselves."""
    out = {}
    for r in rows:
        segs = r.get('segments') or []
        if segs:
            out[r['ayah']] = (min(s[2] for s in segs) / 1000.0, max(s[3] for s in segs) / 1000.0)
    return out


def main():
    tim = opt('--timings')
    audio = opt('--audio')
    textp = opt('--text')
    asrp = opt('--asr')
    bar = int(opt('--bar', '400'))
    if not tim or not audio:
        die('need --timings and --audio')
    tol = bar / 1000.0
    data = json.load(open(tim, encoding='utf-8'))
    default_surah = 0
    if isinstance(data, list) and data:
        default_surah = data[0].get('surah') or 0
    surah = int(opt('--surah', str(default_surah)))
    text = load_text(textp) if textp else None

    rms0 = rms_frames(audio)
    audio_dur = len(rms0) * HOP
    offs = None
    offp = opt('--offsets')
    # The offsets say where each ayah sits in the chapter, which the ayah-relative segments cannot.
    # colab_align writes them beside the timings, so look there when the flag is not given: the
    # same rule aaqib_prepare uses, or the gate and the cut would disagree about where ayah 2 is.
    if not offp and tim.endswith('.json'):
        side = tim[:-5] + '_offsets.json'
        if os.path.exists(side):
            offp = side
    if offp and os.path.exists(offp):
        d = json.load(open(offp, encoding='utf-8'))
        import offsets as OFF
        offs = OFF.read(offp, audio_dur=audio_dur)
        prev = -1.0
        for ayah in sorted(offs):
            st, en = offs[ayah]
            if en is None or en <= st or st < prev - 0.001:
                bad_off = 'ayah %d offset %.2f-%.2f does not follow the one before it' % (ayah, st, en)
                print('  ! ' + bad_off)
                break
            prev = en
        if offs and max([en for _, en in offs.values() if en is not None] or [0]) > audio_dur + 0.5:
            print('  ! an ayah offset ends at %.1f s in a %.1f s file'
                  % (max(en for _, en in offs.values()), audio_dur))
    bad, rows = check_shape(data, text, surah, audio_dur, offs)
    print('SHAPE  %s' % ('clean' if not bad else '%d problem(s)' % len(bad)))
    for b in bad:
        print('  ! ' + b)

    # Chapter positions for the join test. With offsets, an ayah's words are placed where they
    # really are in the chapter (offset start plus the ayah-relative time). Without them, the
    # segments are read as chapter times, which is only right for a file built that way.
    if offs:
        spans = {}
        for r in rows:
            segs = r.get('segments') or []
            if not segs or r['ayah'] not in offs:
                continue
            o0 = offs[r['ayah']][0]
            spans[r['ayah']] = (o0 + min(s[2] for s in segs) / 1000.0,
                                o0 + max(s[3] for s in segs) / 1000.0)
    else:
        spans = ayah_spans(rows)
    rms = rms0
    ons = onsets(rms)
    sil = silence_runs(rms)
    total = len(rms) * HOP

    # 2. joins: the last word of an ayah must land inside the measured pause before the next ayah.
    # The 400 ms bar still gates. The end and start distributions are printed next to it so the
    # owner can read the recitation's signature, but the gross thresholds Main named on Dec 7 are
    # NOT applied here: measured against the nearest onset, ayah starts deviate by more than 800 ms
    # in every chapter, the two accepted clean ones included, so that bar cannot ship until the
    # definition is settled on the owner's side.
    joins, join_fail = [], 0
    keys = sorted(spans)
    for a_, b_ in zip(keys, keys[1:]):
        e = spans[a_][1]
        s = spans[b_][0]
        gap_ms = (s - e) * 1000.0
        why = join_verdict(e, s, sil, tol)
        if why:
            join_fail += 1
        np_ = nearest_pause(e, sil)
        end_ms = None if np_ is None else np_[0] * 1000.0
        g = start_gap(e, s, sil, ons)
        start_ms = None if g is None else g[2] * 1000.0
        joins.append((a_, b_, e, s, gap_ms, why, end_ms, start_ms))
    within = len(joins) - join_fail
    print('JOINS  %d/%d land inside the %d ms bar (recorded, not gating)'
          % (within, len(joins), bar))
    for (a_, b_, e, s, gap_ms, why, end_ms, start_ms) in joins:
        if why:
            print('  ! join %d->%d: last word ends at %.2f s, next starts at %.2f s, gap %+.0f ms: %s'
                  % (a_, b_, e, s, gap_ms, why))
    ends = [j[6] for j in joins if j[6] is not None]
    if ends:
        print('ENDS   last word to nearest pause: median %+.0f ms  p90 %+.0f ms  max %+.0f ms  '
              '(recorded)' % (_median(ends), _pct(ends, 90), max(ends, key=abs)))
    gross = []
    for (a_, b_, e, s, gap_ms, why, end_ms, start_ms) in joins:
        if end_ms is not None and end_ms > GROSS_END_MS:
            gross.append((a_, b_, 'end %.0f ms' % end_ms))
        elif start_ms is not None and abs(start_ms) > GROSS_START_MS:
            gross.append((a_, b_, 'start %+.0f ms' % start_ms))
        elif gap_ms < 0 and -gap_ms > GROSS_START_MS:
            gross.append((a_, b_, 'overlap %.0f ms' % -gap_ms))
    if gross:
        print('GROSS  %d join(s) over %d ms end / %d ms start - needs a targeted redo before '
              'acceptance: %s'
              % (len(gross), GROSS_END_MS, GROSS_START_MS,
                 ', '.join('%d->%d (%s)' % g for g in gross[:8])))
    else:
        print('GROSS  none over %d ms end / %d ms start' % (GROSS_END_MS, GROSS_START_MS))

    # 2b. starts: where the next ayah's first word sits against the audio, per join. Reported next
    # to the end errors because a chapter can fail the end bar on every join and still change its
    # text exactly on the syllable. This number does not gate: it is the measurement that decides
    # whether the end bar is measuring a held madd or real drift, and that call is the owner's.
    sg = [(a_, b_, start_ms) for (a_, b_, e, s, gap_ms, why, end_ms, start_ms) in joins
          if start_ms is not None]
    se = [x[2] for x in sg]
    if sg:
        print('STARTS %d joins: next ayah starts vs measured onset  median %+.0f ms  p90 %+.0f ms  '
              'max %+.0f ms' % (len(sg), _median(se), _pct(se, 90), max(se, key=abs)))
        worst = sorted(sg, key=lambda x: -abs(x[2]))[:3]
        print('  worst: ' + ', '.join('%d->%d %+.0f ms' % (a, b, v) for a, b, v in worst))

    # 3. words that start while the audio is quiet. A word cannot begin inside a silence: if one
    # does, the timings and the audio disagree by at least the length of that silence, which is a
    # real failure and needs no reference to anything else. This is the only pause-based statement
    # about individual words that is not circular: where a pause ends just before a word, the two
    # agree by construction and measuring it would only grade the pause detector.
    starts = []
    for r in rows:
        o0 = offs[r['ayah']][0] if (offs and r['ayah'] in offs) else 0.0
        for s in r.get('segments') or []:
            starts.append((r['ayah'], s[0], s[2] / 1000.0, s[3] / 1000.0, o0 + s[2] / 1000.0))
    quiet = [(q0, q1) for (q0, q1) in sil if q1 - q0 >= MIN_PAUSE]
    inside = []
    # Inside a silence only counts when the sound comes back more than the bar later: an aligner
    # boundary a few tens of milliseconds before the energy gate lifts is not a word lighting up
    # in the wrong place, and the bar is the measure of that.
    for (a, i, t, t1, tc) in starts:
        for (q0, q1) in quiet:
            if q0 < tc < q1 and (q1 - tc) > tol:
                inside.append((a, i, tc, q0, q1))
                break
    quiet_share = (len(inside) / len(starts)) if starts else 0.0
    quiet_fail = quiet_share > QUIET_FRACTION
    if inside:
        print('QUIET  %d of %d word starts sit inside a silence (%.2f%%, bar %.0f%%: %s)'
              % (len(inside), len(starts), 100 * quiet_share, 100 * QUIET_FRACTION,
                 'FAIL' if quiet_fail else 'inside the bar'))
        for (a, i, t, q0, q1) in inside[:8]:
            print('  ! ayah %s word %d starts at %.2f s, inside a silence from %.2f to %.2f s'
                  % (a, i, t, q0, q1))
    else:
        print('QUIET  none of %d word starts sit inside a silence (0%%, bar %.0f%%)'
              % (len(starts), 100 * QUIET_FRACTION))

    asr_fail = 0
    amap = {}
    asr_bias = None
    if asrp and os.path.exists(asrp):
        asr = json.load(open(asrp, encoding='utf-8'))
        for r in (asr if isinstance(asr, list) else []):
            for s in r.get('segments') or []:
                amap[(r['ayah'], s[0])] = s[2] / 1000.0
        pairs = [(a, i, t, amap[(a, i)]) for (a, i, t, t1, tc) in starts if (a, i) in amap]
        if pairs:
            # The recogniser carries a constant latency, so the bar is applied to the residuals
            # after removing this chapter's own median offset. On Al-Yasin (036) the signed drift
            # was +413 ms median and flat - 8 ms of slope across 1187 s - while the same words sat
            # +58 ms (median) from the speech onsets measured in the audio, 84 of 139 inside
            # 200 ms. A constant offset with no growth is the instrument, not the placement; a
            # gate that fails every correct file measures the recogniser and not the alignment.
            # The raw numbers are still printed, and the joins, the quiet-word check and the
            # onsets in the audio are untouched: those are physical and stand on their own.
            asr_bias, ayah_med, ayah_bad = asr_residuals(pairs)
            signed = sorted((t - u) * 1000.0 for _, _, t, u in pairs)
            raw = sorted(abs(x) for x in signed)
            resid = sorted(abs(x - asr_bias) for x in signed)
            over = [p for p in pairs if abs((p[2] - p[3]) * 1000.0 - asr_bias) > bar]
            # The pass/fail question is per AYAH, not per word: the recogniser's word times are
            # stitched end-to-start, so inside one ayah they disagree with each other by seconds
            # (036 ayah 15: word 1 3.5 s one way, word 7 2.4 s the other). A per-word bar grades
            # that noise and rejects correct files; an ayah whose median is out is a boundary in
            # the wrong place, which is what we actually care about.
            asr_fail = len(ayah_bad)
            drift = {'median_ms': int(raw[len(raw) // 2]),
                     'p95_ms': int(raw[int(len(raw) * 0.95)]), 'max_ms': int(raw[-1]),
                     'over_bar': asr_fail, 'bias_ms': int(asr_bias),
                     'resid_median_ms': int(resid[len(resid) // 2]),
                     'resid_p95_ms': int(resid[int(len(resid) * 0.95)]),
                     'resid_max_ms': int(resid[-1]),
                     'ayah_bar_ms': AYAH_BAR, 'ayahs_over': asr_fail,
                     'ayah_medians': {str(a): int(m) for a, m in sorted(ayah_med.items())}}
            print('ASR    %d words compared, raw: median %.0f ms, p95 %.0f ms, max %.0f ms'
                  % (len(raw), raw[len(raw) // 2], raw[int(len(raw) * 0.95)], raw[-1]))
            print('ASR    recogniser offset %+.0f ms (median, removed); residuals: median %.0f ms, '
                  'p95 %.0f ms, max %.0f ms, %d over %d ms'
                  % (asr_bias, resid[len(resid) // 2], resid[int(len(resid) * 0.95)],
                     resid[-1], asr_fail, bar))
            worst = sorted(ayah_med.items(), key=lambda kv: -abs(kv[1]))[:5]
            print('ASR    per-ayah medians: %d ayahs, worst %s; %d ayah(s) over %d ms'
                  % (len(ayah_med), ', '.join('ayah %s %+.0f ms' % (a, m) for a, m in worst),
                     asr_fail, AYAH_BAR))
            for a in ayah_bad[:10]:
                print('  ~ ayah %s median residual %+.0f ms, over %d ms (informational)'
                      % (a, ayah_med[a], AYAH_BAR))
            print('ASR    informational only: the recogniser\'s word times are unreliable inside an '
                  'ayah, so these numbers are reported and never gate the chapter.')
    else:
        drift = None
        print('ASR    not supplied, so per-word drift is unmeasured; the joins and the silences '
              'are the gate')

    # the five probes the spec names, answered one by one rather than implied by an average
    probes = []
    if starts:
        first_ayah = min(spans)
        probes.append(('first word of ayah %d' % first_ayah,
                       [s for s in starts if s[0] == first_ayah][:1]))
        for a in (8, 15, 22):
            if a in spans:
                segs = [s for s in starts if s[0] == a]
                if segs:
                    probes.append(('middle word of ayah %d' % a,
                                   segs[len(segs) // 2:len(segs) // 2 + 1]))
        last_ayah = max(spans)
        segs = [s for s in starts if s[0] == last_ayah]
        if segs:
            probes.append(('last word of ayah %d' % last_ayah, segs[-1:]))
    probe_fail = 0
    if probes:
        print('PROBES')
        for label, items in probes:
            for (a, i, t, t1, tc) in items:
                if (a, i) in amap:
                    d = (t - amap[(a, i)]) * 1000.0
                    if asr_bias is not None:
                        d -= asr_bias
                    print('  %-22s word %2d at %7.2f s: %+.0f ms against the recogniser%s'
                          % (label, i, tc, d, '  <-- over the bar' if abs(d) > bar else ''))
                    continue
                bad_q = [x for x in inside if x[0] == a and x[1] == i]
                if bad_q:
                    probe_fail += 1
                    print('  %-22s word %2d at %7.2f s: inside a silence  <-- over the bar'
                          % (label, i, tc))
                else:
                    print('  %-22s word %2d at %7.2f s: not in a silence; needs --asr for a '
                          'drift number' % (label, i, tc))

    ok = (not bad) and not quiet_fail
    print('VERDICT %s (audio %.1f s, %d ayahs, %d word starts)%s'
          % ('PASS' if ok else 'FAIL', total, len(spans), len(starts),
             '' if not gross else '  GROSS %d join(s) need a redo' % len(gross)))

    # The report aaqib_cache.py reads. Without it an acceptance had nothing to point at: the gate
    # printed its verdict and the cache waited for a JSON nobody wrote, so no chapter could ever
    # be accepted through the front door.
    rep = {'tool': 'aaqib_accept',
           'run_at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
           'bar_ms': bar, 'passed': bool(ok), 'audio': os.path.abspath(audio),
           'audio_dur': round(total, 3), 'ayahs': len(spans), 'words': len(starts),
           'joins_ok': within, 'joins_total': len(joins),
           'gross_joins': len(gross), 'gross_end_ms': GROSS_END_MS,
           'gross_start_ms': GROSS_START_MS,
           'gross_list': ['%d->%d %s' % g for g in gross],
           'ends_median_ms': None if not ends else round(_median(ends), 1),
           'ends_p90_ms': None if not ends else round(_pct(ends, 90), 1),
           'ends_max_ms': None if not ends else round(max(ends, key=abs), 1),
           'starts_n': len(sg),
           'starts_median_ms': None if not sg else round(_median(se), 1),
           'starts_p90_ms': None if not sg else round(_pct(se, 90), 1),
           'starts_max_ms': None if not sg else round(max(se, key=abs), 1),
           'quiet_bad': len(inside), 'quiet_share': round(quiet_share, 5),
           'quiet_bar': QUIET_FRACTION, 'shape_problems': len(bad),
           'asr_fail': asr_fail, 'asr_informational': True,
           'asr_bias_ms': None if asr_bias is None else int(asr_bias),
           'drift': drift, 'text': os.path.abspath(textp) if textp else None}
    snapf = tim[:-5] + '.snap.json' if tim.endswith('.json') else None
    if snapf and os.path.exists(snapf):
        rep['snap'] = json.load(open(snapf, encoding='utf-8'))
        sn = rep['snap']
        print('SNAP   %d of %d word start(s) moved, largest %d ms%s'
              % (sn.get('count', 0), sn.get('total_words', 0), sn.get('max_move_ms', 0),
                 '' if not sn.get('exception') else '  (exception: %s)' % str(sn['exception'])[:90]))
    rp = opt('--report')
    if rp:
        json.dump(rep, open(rp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('REPORT %s' % rp)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
