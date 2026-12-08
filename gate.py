#!/usr/bin/env python3
"""Standalone look gate: does a candidate clip pass the background rules, and if not, why.

    python3 gate.py /downloads/ayat/pool/coverr-some-clip.mp4 [more clips...]

Prints one line per clip: PASS with its measured shares and duration, or REFUSED with the same
reason the build would give. Exit 1 if any clip is refused. It records nothing, denies nothing and
moves no files, so it is safe to run on a candidate before it enters the pool.

The numbers it measures are the ones backgrounds.py enforces while picking:
  palette  more than 5% of a frame red at saturation above 0.50        (framecheck.palette_break)
  pale     more than 30% of a frame above 0.82 luma                    (BRIGHT_SHARE_LIMIT)
  glare    more than 10% of the lower two thirds above 0.95 luma       (GLARE_SHARE_LIMIT)
  warm     more than 22% warm saturated colour: allowed once per set   (WARM_SHARE_LIMIT)
A clip shorter than the background it has to fill is slowed to fit, and slowed footage frequently
fails the no-repeat check, so the duration line says whether slowing would be needed.
"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import framecheck
import backgrounds as B

SHORT_BACKGROUND = 112.0   # a 110 s short needs T+2 s of background


def duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return float((r.stdout or '').strip())
    except ValueError:
        return None


def check(path):
    """The build's own verdict for a clip path.

    framecheck works on a pool slug and resolves it to /downloads/ayat/pool/<slug>.mp4 itself, so
    a path is turned back into its slug and the resolved file is compared with the one asked for.
    A clip the checks cannot measure is UNMEASURED, never a pass: an unreadable file used to come
    back as (None, None, None) and would have been reported as a clean clip.
    """
    slug = os.path.basename(path)
    if slug.endswith('.mp4'):
        slug = slug[:-4]
    resolved = framecheck._clip_path(slug)
    if os.path.abspath(resolved) != os.path.abspath(path):
        return None, ('the gate only measures clips inside the pool (%s); this file resolves to %s'
                      % (resolved, path)), None
    why = framecheck.refusal(slug)
    if why:
        return False, why, None
    bright, warm, glare = framecheck.look_stats(slug)
    if bright is None:
        return None, 'unmeasurable: ffmpeg returned no frames for this file', None
    bad = []
    if bright > B.BRIGHT_SHARE_LIMIT:
        bad.append('%.0f%% pale field, limit %.0f%%' % (bright * 100, B.BRIGHT_SHARE_LIMIT * 100))
    if glare > B.GLARE_SHARE_LIMIT:
        bad.append('%.0f%% blown white in the lower frame, limit %.0f%%'
                   % (glare * 100, B.GLARE_SHARE_LIMIT * 100))
    stats = {'bright': bright, 'warm': warm, 'glare': glare, 'duration': duration(path)}
    return (not bad), '; '.join(bad), stats


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    refused = 0
    for path in argv:
        ok, why, st = check(path)
        d = (st or {}).get('duration') or 0.0
        if ok is None:
            refused += 1
            print('UNMEASURED %s  %s' % (os.path.basename(path), why))
        elif ok:
            note = ''
            if d < SHORT_BACKGROUND:
                note = ('  SHORT: %.0f s, so it would be slowed to fill a 110 s background, and '
                        'slowed clips often fail the no-repeat check' % d)
            print('PASS %s  bright %.0f%% warm %.0f%% glare %.0f%%  %.0f s%s'
                  % (os.path.basename(path), ((st['bright'] or 0) * 100),
                     ((st['warm'] or 0) * 100), ((st['glare'] or 0) * 100), d, note))
        else:
            refused += 1
            print('REFUSED %s  %s  (%.0f s)' % (os.path.basename(path), why, d))
    return 1 if refused else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
