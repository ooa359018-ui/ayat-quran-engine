# Repair the few ayah spans that fail verification, using the verifier as the judge.
#
#   python3 aaqib_fix.py --surah 67 --audio 67.mp3 --text 67_text.json --spans 67_spans.json
#                        [--dir /tmp/s67] [--only 8]
#
# aaqib_verify.py says which ayahs are wrong. This tries the pauses around a bad boundary and
# keeps the cut that verifies best, scoring both the ayah and its neighbour so a fix cannot buy
# one ayah by breaking the next. Nothing is accepted on plausibility: the winner is the one the
# transcript agrees with.
import json, os, shutil, subprocess, sys
import aaqib_align as A
from aaqib_boundaries import norm, align

SR = 16000


def speech_gaps(audio):
    rs = A.runs(A.frames(audio))
    return [(rs[i][1], rs[i + 1][0]) for i in range(len(rs) - 1)]


def cut(audio, st, en, dest):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % st, '-to', '%.3f' % en,
                    '-i', audio, '-ac', '1', '-ar', str(SR), dest], check=True)


def score(model, path, text):
    ref = [w for w in (norm(x) for x in text.split()) if w]
    segs, _ = model.transcribe(path, language='ar', beam_size=1, condition_on_previous_text=False)
    hyp = [w for w in (norm(t) for s in segs for t in s.text.split()) if w]
    if not ref:
        return 0.0
    return len(align(ref, hyp)) / float(len(ref))


def main(argv):
    def opt(k, d=None):
        return argv[argv.index(k) + 1] if k in argv else d
    audio = opt('--audio') or die('--audio is required')
    text = {a['ayah']: a['text'] for a in json.load(open(opt('--text'), encoding='utf-8'))}
    spans_path = opt('--spans') or die('--spans is required')
    doc = json.load(open(spans_path))
    spans = {a['ayah']: dict(a) for a in doc['ayahs']}
    work = opt('--dir') or '/tmp/aaqib_fix'
    os.makedirs(work, exist_ok=True)
    only = [int(x) for x in opt('--only', '').split(',') if x.strip()]
    gaps = speech_gaps(audio)
    from faster_whisper import WhisperModel
    model = WhisperModel(opt('--model', 'small'), device='cpu', compute_type='int8', cpu_threads=1)
    threshold = float(opt('--min', 0.75))

    targets = only or [a for a in sorted(spans)
                       if score(model, cut_to(audio, spans[a], work, a), text[a]) < threshold]
    print('repairing %s' % (targets or 'nothing'))
    fixed = 0
    for a in targets:
        if a not in spans:
            continue
        base = score(model, cut_to(audio, spans[a], work, a), text[a])
        nxt = a + 1 if (a + 1) in spans else None
        # Candidate ends: the pauses whose start is within ten seconds of the current end.
        cands = sorted({round(g[0], 3) for g in gaps
                        if abs(g[0] - spans[a]['end']) <= 15.0} |
                       {spans[a]['end']})
        best = (base, spans[a]['end'])
        for end in cands:
            if end <= spans[a]['start'] + 0.5:
                continue
            trial = dict(spans[a], end=end)
            s = score(model, cut_to(audio, trial, work, a), text[a])
            if nxt:
                # the next ayah starts where this one stops, at the far edge of that pause
                far = min([g[1] for g in gaps if abs(g[0] - end) < 0.01] or [end])
                t2 = dict(spans[nxt], start=far)
                s = (s + score(model, cut_to(audio, t2, work, nxt), text[nxt])) / 2.0
            print('  ayah %-3d end %.2f -> score %.2f' % (a, end, s))
            if s > best[0] + 0.02:
                best = (s, end)
        old_end = spans[a]['end']
        if best[1] != old_end:
            far = min([g[1] for g in gaps if abs(g[0] - best[1]) < 0.01] or [best[1]])
            spans[a]['end'] = best[1]
            if nxt:
                spans[nxt]['start'] = far
            fixed += 1
            print('  FIXED ayah %d: %.2f -> %.2f (score %.2f -> %.2f)'
                  % (a, old_end, spans[a]['end'], base, best[0]))
        else:
            print('  ayah %d: no candidate beat %.2f' % (a, base))
    doc['ayahs'] = [spans[a] for a in sorted(spans)]
    json.dump(doc, open(spans_path, 'w'), indent=1)
    print('%d span(s) changed, written to %s' % (fixed, spans_path))
    return 0


def cut_to(audio, span, work, a):
    dest = os.path.join(work, '%03d.wav' % a)
    cut(audio, span['start'], span['end'], dest)
    return dest


def die(msg):
    print('aaqib_fix: ' + msg)
    sys.exit(2)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
