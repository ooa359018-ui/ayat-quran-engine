#!/usr/bin/env python3
"""Squeeze one pool clip in segments, because a single 4K re-encode outruns the
two-minute ceiling on one shell command.

Measured 2026-12-11: 10 s of 4K -> 720p veryfast/CRF20 costs 38 s of CPU, so a
60 s clip needs ~230 s and a 120 s clip ~460 s. Same recipe as pool_squeeze.py
(preset veryfast, crf 20, scale=-2:720, -an, metadata stripped), only split in
time so each piece fits a command.

  python3 squeeze_seg.py SLUG            # what is left for this clip
  python3 squeeze_seg.py SLUG --do N     # encode segment N (0-based)
  python3 squeeze_seg.py SLUG --finalize # concat, verify, replace, log

Segments land beside the clip as SLUG.sq.partNN.mp4; --finalize refuses unless
every part is there, checks the concatenated duration against the original, and
appends the same row pool_squeeze.py writes to pool_squeezed.jsonl.
"""
import argparse, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
LOG = os.path.join(HERE, 'pool_squeezed.jsonl')
SEG = 20.0  # seconds of video per segment: ~76 s of CPU, safely inside one command


def duration(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def already(slug):
    if not os.path.exists(LOG):
        return False
    for line in open(LOG, encoding='utf-8'):
        try:
            if json.loads(line).get('slug') == slug:
                return True
        except ValueError:
            pass
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('slug')
    ap.add_argument('--do', type=int, default=None)
    ap.add_argument('--finalize', action='store_true')
    a = ap.parse_args()
    p = os.path.join(D, 'pool', a.slug + '.mp4')
    if not os.path.exists(p):
        print('no such clip: %s' % p)
        return 2
    if already(a.slug):
        print('%s is already recorded as squeezed' % a.slug)
        return 0
    dur = duration(p)
    if dur is None:
        print('cannot read the duration of %s' % p)
        return 2
    n = max(1, int(-(-dur // SEG)))
    parts = [p + '.sq.part%02d.mp4' % i for i in range(n)]
    have = [i for i, q in enumerate(parts) if os.path.exists(q)]
    before_mb = os.path.getsize(p) / 1e6

    if a.do is not None:
        if not 0 <= a.do < n:
            print('segment %d out of range 0..%d' % (a.do, n - 1))
            return 2
        start = a.do * SEG
        length = min(SEG, dur - start)
        t0 = time.time()
        r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % start,
                            '-t', '%.3f' % length, '-i', p, '-map', '0:v:0',
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                            '-vf', 'scale=-2:720', '-an', '-map_metadata', '-1',
                            parts[a.do]], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(parts[a.do]):
            print('FAILED segment %d: %s' % (a.do, (r.stderr or '').strip()[:200]))
            return 1
        print('segment %d/%d of %s: %.1f s of video in %.0f s (%.1f MB)'
              % (a.do + 1, n, a.slug, length, time.time() - t0,
                 os.path.getsize(parts[a.do]) / 1e6))
        return 0

    if a.finalize:
        missing = [i for i in range(n) if not os.path.exists(parts[i])]
        if missing:
            print('missing segments: %s' % missing)
            return 2
        lst = p + '.sq.list.txt'
        with open(lst, 'w', encoding='utf-8') as fh:
            for q in parts:
                fh.write("file '%s'\n" % q)
        tmp = p + '.sq.tmp.mp4'
        r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0',
                            '-i', lst, '-c', 'copy', '-map_metadata', '-1', tmp],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(tmp):
            print('FAILED concat: %s' % (r.stderr or '').strip()[:200])
            return 1
        after = duration(tmp)
        if after is None or dur is None or abs(after - dur) > 0.1:
            print('REFUSED %s: duration %s -> %s' % (a.slug, dur, after))
            os.remove(tmp)
            return 1
        new_mb = os.path.getsize(tmp) / 1e6
        os.replace(tmp, p)
        for q in parts + [lst]:
            if os.path.exists(q):
                os.remove(q)
        with open(LOG, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps({'slug': a.slug, 'before_mb': round(before_mb, 1),
                                 'after_mb': round(new_mb, 1), 'duration_s': after,
                                 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                                 'segments': n}, ensure_ascii=False) + '\n')
        print('squeezed %s: %.1f -> %.1f MB, %.1f s kept exactly' % (a.slug, before_mb, new_mb, after))
        return 0

    print('%s: %.1f s, %d segment(s), have %s' % (a.slug, dur, n, have))
    return 0


if __name__ == '__main__':
    sys.exit(main())
