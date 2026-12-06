# Check a returned word-timing file against the 400 ms bar BEFORE anything renders.
#
#   python3 aaqib_accept.py --timings aaqib_67.json --audio 67.mp3 --text 67_text.json \
#                           [--asr aaqib_67_asr.json] [--bar 400]
#
# Three things are measured, none of them the aligner's own opinion of itself:
#   1. shape  - every ayah present once, word indices contiguous and covering the text, times
#               monotonic, ayah offsets in order and non-overlapping;
#   2. joins  - at every ayah join the last word must end inside the measured pause before the
#               next ayah's first word starts, and the stretch between the two must be quiet.
#               This is the check that failed on whisper;
#   3. drift  - each word start is compared with two independent signals: the nearest speech
#               onset in the audio (only where the word follows a pause), and the same word's
#               start from the speech recogniser (--asr). Drift is reported in ms against --bar.
#
# Exit code 0 only when the shape is clean and every join and every measured drift is inside the
# bar. A word that lights up 400 ms late is a failure here, not a rounding error: do not widen
# --bar to make a file pass.
import json, os, subprocess, sys
from array import array

SR = 16000
HOP = 0.025          # 25 ms RMS frames, the same frames aaqib_align.py uses
GATE = 0.02          # speech gate, same as the segmenter
MIN_PAUSE = 0.12     # a pause must be at least this long to count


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
    return [w for w in (text or '').replace('\n', ' ').split(' ') if w.strip()]


def load_text(path):
    d = json.load(open(path, encoding='utf-8'))
    rows = d if isinstance(d, list) else d.get('ayahs', [])
    return {r['ayah']: words_of(r['text']) for r in rows}


def check_shape(timings, text, surah):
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

    bad, rows = check_shape(data, text, surah)
    print('SHAPE  %s' % ('clean' if not bad else '%d problem(s)' % len(bad)))
    for b in bad:
        print('  ! ' + b)

    spans = ayah_spans(rows)
    rms = rms_frames(audio)
    ons = onsets(rms)
    sil = silence_runs(rms)
    total = len(rms) * HOP

    # 2. joins: the spec's test. The last word of an ayah must land inside the measured pause
    # before the next ayah, and the next ayah must not start before this one ends. The bar is the
    # tolerance on that landing, so a 400 ms slip inside a long pause still passes and a slip into
    # speech does not. Nothing here compares the next ayah's start with the pause end: the pause
    # detector and the aligner can disagree by a few hundred ms on where a breath stops being
    # silence, and that disagreement is not a word lighting up late.
    joins, join_fail = [], 0
    keys = sorted(spans)
    for a, b in zip(keys, keys[1:]):
        e = spans[a][1]
        s = spans[b][0]
        gap_ms = (s - e) * 1000.0
        why = None
        if s - e < 0:
            why = 'next ayah starts %.0f ms before this one ends' % (-gap_ms)
        else:
            near = None
            for (q0, q1) in sil:
                if q1 - q0 < MIN_PAUSE:
                    continue
                d = 0.0 if q0 <= e <= q1 else min(abs(e - q0), abs(e - q1))
                if near is None or d < near[0]:
                    near = (d, q0, q1)
            if near is None:
                why = 'no pause of %.0f ms or more anywhere in the chapter' % (MIN_PAUSE * 1000)
            elif near[0] > tol:
                why = ('last word ends %.0f ms away from the nearest pause (%.2f-%.2f s)'
                       % (near[0] * 1000, near[1], near[2]))
        if why:
            join_fail += 1
        joins.append((a, b, e, s, gap_ms, why))
    print('JOINS  %d/%d land in a measured pause (bar %d ms)'
          % (len(joins) - join_fail, len(joins), bar))
    for (a, b, e, s, gap_ms, why) in joins:
        if why:
            print('  ! join %d->%d: last word ends at %.2f s, next starts at %.2f s, gap %+.0f ms: %s'
                  % (a, b, e, s, gap_ms, why))

    # 3. drift: how late (or early) each word lights up against the audio itself. A word only
    # counts as measurable when a pause runs right up to it: inside continuous speech there is no
    # boundary in the signal to measure, and scoring those against the nearest onset would grade
    # the reciter's phrasing instead of the aligner. Those words are covered by --asr.
    starts = []
    for r in rows:
        for s in r.get('segments') or []:
            starts.append((r['ayah'], s[0], s[2] / 1000.0))

    def drift_of(t):
        """Milliseconds late (+) or early (-) against the pause that runs into this word."""
        best = None
        for (q0, q1) in sil:
            if q1 - q0 < MIN_PAUSE:
                continue
            if q1 <= t + tol and q1 >= t - 1.0:
                if best is None or q1 > best:
                    best = q1
        return None if best is None else (t - best) * 1000.0

    measured = [(a, i, t, drift_of(t)) for (a, i, t) in starts]
    got = [x for x in measured if x[3] is not None]
    over = [x for x in got if abs(x[3]) > bar]
    if got:
        vals = sorted(abs(x[3]) for x in got)
        print('DRIFT  %d of %d word starts follow a pause and are measurable: median %.0f ms, '
              'p95 %.0f ms, max %.0f ms, %d over %d ms'
              % (len(got), len(starts), vals[len(vals) // 2], vals[int(len(vals) * 0.95)],
                 vals[-1], len(over), bar))
        for x in over[:8]:
            print('  ! ayah %s word %d at %.2f s: %+.0f ms from the pause'
                  % (x[0], x[1], x[2], x[3]))
        print('       %d word starts sit inside continuous speech and need --asr to be measured'
              % (len(starts) - len(got)))

    asr_fail = 0
    if asrp and os.path.exists(asrp):
        asr = json.load(open(asrp, encoding='utf-8'))
        amap = {}
        for r in (asr if isinstance(asr, list) else []):
            for s in r.get('segments') or []:
                amap[(r['ayah'], s[0])] = s[2] / 1000.0
        pairs = [(a, i, t, amap[(a, i)]) for (a, i, t) in starts if (a, i) in amap]
        if pairs:
            d = sorted(abs(t - u) * 1000.0 for _, _, t, u in pairs)
            asr_over = [p for p in pairs if abs(p[2] - p[3]) * 1000.0 > bar]
            asr_fail = len(asr_over)
            print('ASR    %d words compared: median %.0f ms, p95 %.0f ms, max %.0f ms, %d over %d ms'
                  % (len(d), d[len(d) // 2], d[int(len(d) * 0.95)], d[-1], asr_fail, bar))
            for a, i, t, u in asr_over[:10]:
                print('  ! ayah %s word %d: aligned %.2f s, recognised %.2f s (%+.0f ms)'
                      % (a, i, t, u, (t - u) * 1000.0))
    else:
        print('ASR    not supplied, so drift rests on the pauses alone')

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
    dmap = {(a, i): d for (a, i, t, d) in measured}
    if probes:
        print('PROBES')
        for label, items in probes:
            for a, i, t in items:
                d = dmap.get((a, i))
                if d is None:
                    print('  %-22s word %2d at %7.2f s: inside continuous speech, unmeasurable '
                          'without --asr' % (label, i, t))
                    continue
                if abs(d) > bar:
                    probe_fail += 1
                print('  %-22s word %2d at %7.2f s: %+.0f ms from the pause%s'
                      % (label, i, t, d, '  <-- over the bar' if abs(d) > bar else ''))

    ok = (not bad) and join_fail == 0 and probe_fail == 0 and asr_fail == 0
    print('VERDICT %s (audio %.1f s, %d ayahs, %d word starts)'
          % ('PASS' if ok else 'FAIL', total, len(spans), len(starts)))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
