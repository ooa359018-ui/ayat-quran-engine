"""Unassigned speech in the gaps between ayahs - the direct test for a gross join.

Main, Dec 7: gross means detected speech frames in a gap with no word span over them, not
distance to a pause. A join can put its next word on a real onset and still leave seconds of
recitation in the gap with nothing assigned to it, which is why distance-to-pause read 004
51->52 and 120->121 as fine. Distance stays recorded here as a diagnostic only.

usage: python3 joins_check.py 003 [004 ...] [--min 0.5] [--json out.json]

Reads /downloads/align/<c>/aaqib_<c>.json plus its _offsets sidecar, and the manifest audio at
/downloads/ayat/aaqib/<c>.mp3. Frames and gate are the ones aaqib_accept.py uses (25 ms, 0.02).
"""

import json
import os
import subprocess
import sys
from array import array

import offsets as OFF

SR, HOP, GATE = 16000, 0.025, 0.02
MIN_RUN = 0.5


def opt(k, d=None):
    a = sys.argv
    return a[a.index(k) + 1] if k in a else d


def rms_frames(path):
    """One RMS value per 25 ms frame, 16 kHz mono - the same frames the gate uses."""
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
        out.append((acc / step) ** 0.5 / 32768.0)
    return out


def ayah_spans(rows, offs):
    spans = {}
    for r in rows:
        segs = r.get('segments') or []
        if not segs or (offs and r['ayah'] not in offs):
            continue
        o0 = offs[r['ayah']][0] if offs else 0.0
        spans[r['ayah']] = (o0 + min(s[2] for s in segs) / 1000.0,
                            o0 + max(s[3] for s in segs) / 1000.0)
    return spans


def pauses(rms, min_pause=0.12):
    runs, i, n = [], 0, len(rms)
    while i < n:
        if rms[i] <= GATE:
            j = i
            while j < n and rms[j] <= GATE:
                j += 1
            if (j - i) * HOP >= min_pause:
                runs.append((i * HOP, j * HOP))
            i = j
        else:
            i += 1
    return runs


def unassigned_in_gap(rms, t0, t1, min_run):
    """Runs of speech frames between t0 and t1, longest first, each at least min_run seconds."""
    a = max(0, int(t0 / HOP))
    b = min(len(rms), int(t1 / HOP) + 1)
    runs, i = [], a
    while i < b:
        if rms[i] > GATE:
            j = i
            while j < b and rms[j] > GATE:
                j += 1
            dur = (j - i) * HOP
            if dur >= min_run:
                runs.append((i * HOP, j * HOP, dur))
            i = j
        else:
            i += 1
    runs.sort(key=lambda r: -r[2])
    return runs


def run_chapter(chapter, min_run):
    tim = '/downloads/align/%s/aaqib_%s.json' % (chapter, chapter)
    side = tim[:-5] + '_offsets.json'
    audio = '/downloads/ayat/aaqib/%s.mp3' % chapter
    data = json.load(open(tim, encoding='utf-8'))
    rows = data if isinstance(data, list) else data.get('ayahs', [])
    rms = rms_frames(audio)
    audio_dur = len(rms) * HOP
    offs = OFF.read(side, audio_dur=audio_dur) if os.path.exists(side) else None
    spans = ayah_spans(rows, offs)
    sil = pauses(rms)
    keys = sorted(spans)
    out = []
    for a_, b_ in zip(keys, keys[1:]):
        e, s = spans[a_][1], spans[b_][0]
        gap = s - e
        if gap <= 0:
            continue
        runs = unassigned_in_gap(rms, e, s, min_run)
        near = min(((abs(e - p0), p0, p1) for p0, p1 in sil), default=None)
        out.append({
            'join': '%d->%d' % (a_, b_),
            'gap_s': round(gap, 3),
            'unassigned_runs': [[round(x[0], 2), round(x[1], 2), round(x[2], 2)] for x in runs],
            'unassigned_s': round(sum(x[2] for x in runs), 2),
            'longest_s': round(runs[0][2], 2) if runs else 0.0,
            'end_to_pause_ms': round(near[0] * 1000) if near else None,
        })
    flagged = [r for r in out if r['longest_s'] >= min_run]
    print('===== %s  gaps %d  flagged %d  (>= %.2f s unassigned)' % (chapter, len(out), len(flagged), min_run))
    for r in sorted(flagged, key=lambda r: -r['longest_s']):
        print('  %-9s gap %7.2f s  unassigned %6.2f s  longest %5.2f s  runs %s  end-to-pause %s ms'
              % (r['join'], r['gap_s'], r['unassigned_s'], r['longest_s'],
                 ','.join('%.2f' % u[2] for u in r['unassigned_runs'][:6]), r['end_to_pause_ms']))
    return {'chapter': chapter, 'min_run': min_run, 'gaps': len(out),
            'flagged': len(flagged), 'joins': out}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    for k in ('--min', '--json'):
        if k in sys.argv:
            args = [a for a in args if a != sys.argv[sys.argv.index(k) + 1]]
    if not args:
        print('usage: python3 joins_check.py 003 [004 ...] [--min 0.5] [--json out.json]')
        return 2
    min_run = float(opt('--min', MIN_RUN))
    res = [run_chapter(c, min_run) for c in args]
    jp = opt('--json')
    if jp:
        json.dump(res, open(jp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', jp)
    return 0


if __name__ == '__main__':
    sys.exit(main())
