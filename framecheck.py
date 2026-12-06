#!/usr/bin/env python3
"""The picture decides, not the slug.

Three clips were denied on Dec 6 after they had already been picked: a hot-red flower in a dark
set, a mountain "settlement" whose plate was full of houses and terraced fields, and a palm at
twilight. Every one had a slug the token guard could not read, which is the argument for this
file: a slug is a name, a frame is a picture.

Two jobs, in the order a build needs them.

pool_gate()  a denied slug sitting in the pool blocks the prep and is named there, instead of
             waiting for a selftest to notice after a video has already been built around it.

gate()       every picked clip is sampled and sheeted before the render starts. The palette rule
             is arithmetic and runs in code: a hot saturated red frame in a set that is dark
             greens and greys is measurable, not a taste call. People, buildings, roads, boats
             and anything built are not something this box can call reliably, so the render stops
             after the pick, hands the sheet over, and waits for an approval recorded per clip.

Usage:
  python3 framecheck.py pool
  python3 framecheck.py gate SLUG [SLUG ...]
  python3 framecheck.py approve SLUG [SLUG ...] --by "who" --note "what was seen"
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
POOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pool.json')
APPROVALS = os.path.join(D, 'frame_approvals.json')
SHEETS = os.path.join(D, 'frames', 'picks')

# A frame with this much of it strongly red, at this saturation, is a colour statement rather
# than scenery. Measured on the real clips: the flower that reached the Ar-Rahman cut put 11-12%
# of every frame in that band at saturation 0.70, while treetops sat at 0-1% and a rocky coast at
# 1-3%. It is a tripwire, not a proof: the human look is the gate that actually holds.
RED_SHARE_LIMIT = 0.05
RED_SAT_LIMIT = 0.50


def _slug(c):
    return c if isinstance(c, str) else (c.get('slug') or c.get('clip') or c.get('id'))


def _clip_path(slug):
    return os.path.join(D, 'pool', '%s.mp4' % slug)


def _frames(path, n=8):
    """n evenly spaced 32x32 frames as (mean saturation, red share, saturation of the red pixels)."""
    out = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vf', 'fps=1/3,scale=32:32',
                          '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
                         capture_output=True)
    if out.returncode != 0 or not out.stdout:
        return None
    size = 32 * 32 * 3
    frames = []
    for i in range(0, len(out.stdout) - size + 1, size):
        buf = out.stdout[i:i + size]
        sat_sum = 0.0
        red = 0
        red_sat = 0.0
        px = size // 3
        for j in range(0, size, 3):
            r, g, b = buf[j], buf[j + 1], buf[j + 2]
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = 0.0 if mx == 0 else (mx - mn) / float(mx)
            sat_sum += sat
            if r == mx and (r - max(g, b)) > 15:
                red += 1
                red_sat += sat
        frames.append((sat_sum / px, red / float(px),
                       0.0 if not red else red_sat / float(red)))
        if len(frames) >= n:
            break
    return frames


def palette_break(path):
    """(broken, detail). True when a frame is a saturated colour block rather than scenery."""
    frames = _frames(path)
    if frames is None:
        return None, 'ffmpeg could not read %s' % path
    for i, (sat, red, rsat) in enumerate(frames):
        if red > RED_SHARE_LIMIT and rsat > RED_SAT_LIMIT:
            return True, ('frame %d of %d: %.0f%% of it red at saturation %.2f'
                          % (i + 1, len(frames), red * 100, rsat))
    return False, ('%d frames, the most red measured %.0f%% at saturation %.2f'
                   % (len(frames), 100 * max(r for _, r, _ in frames),
                      max(rs for _, _, rs in frames)))


def sheet(clips, out=None):
    """One image with three frames from each clip, left to right, for a human look."""
    os.makedirs(SHEETS, exist_ok=True)
    out = out or os.path.join(SHEETS, 'pick_%s.jpg'
                              % datetime.now().strftime('%Y%m%d-%H%M%S'))
    inputs, filters = [], []
    for i, c in enumerate(clips):
        p = _clip_path(c)
        dur = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                              '-of', 'csv=p=0', p], capture_output=True, text=True)
        try:
            d = float(dur.stdout.strip())
        except ValueError:
            d = 0.0
        for k, t in enumerate((d * 0.15, d * 0.5, d * 0.85)):
            inputs += ['-ss', '%.2f' % t, '-i', p]
            filters.append('[%d:v]scale=300:-1[v%d]' % (i * 3 + k, i * 3 + k))
    if not filters:
        return None
    stack = ''.join('[v%d]' % i for i in range(len(filters)))
    cmd = ['ffmpeg', '-v', 'error'] + inputs + ['-filter_complex',
                                                ';'.join(filters) + ';' + stack
                                                + 'hstack=%d' % len(filters),
                                                '-frames:v', '1', '-y', out]
    if subprocess.run(cmd, capture_output=True).returncode != 0:
        return None
    return out


def _approvals():
    try:
        with open(APPROVALS, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def approve(clips, by, note):
    rows = _approvals()
    at = datetime.now().astimezone().isoformat(timespec='seconds')
    for c in clips:
        rows[c] = {'ok': True, 'at': at, 'by': by, 'note': note}
    with open(APPROVALS, 'w', encoding='utf-8') as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    return rows


def gate(clips, build_dir=None):
    """Refuse to render on a palette break, and refuse to render footage nobody has looked at.

    Exits the build with the sheet path, so the pick is preserved and the next run resumes rather
    than picking again.
    """
    import backgrounds as b
    problems = []
    for c in clips:
        # A pick can outlive the deny that follows it: base_ids.json is cached, so a clip denied
        # after the pick would otherwise be rendered from cache without anyone looking again.
        if c in b.MANUAL_DENY:
            problems.append('%s: denied in code since it was picked' % c)
            continue
        toks = [t for t in c.split('-') if t in b.BANNED_TOKENS]
        if toks:
            problems.append('%s: carries the banned word(s) %s' % (c, ', '.join(sorted(set(toks)))))
            continue
        p = _clip_path(c)
        if not os.path.exists(p):
            problems.append('%s: no file at %s' % (c, p))
            continue
        broken, detail = palette_break(p)
        if broken is None:
            problems.append('%s: %s' % (c, detail))
        elif broken:
            problems.append('%s: palette break - %s' % (c, detail))
    if problems:
        print('FRAME GATE REFUSED:', flush=True)
        for p in problems:
            print('  ' + p, flush=True)
        sys.exit(3)
    rows = _approvals()
    waiting = [c for c in clips if not rows.get(c, {}).get('ok')]
    if waiting:
        out = sheet(clips, os.path.join(build_dir, 'pick_sheet.jpg') if build_dir else None)
        print('FRAME GATE: waiting for a look at the pick', flush=True)
        for c in clips:
            mark = 'approved' if rows.get(c, {}).get('ok') else 'not looked at yet'
            print('  %s  %s' % (c, mark), flush=True)
        print('  sheet: %s' % out, flush=True)
        print('  after the look: python3 framecheck.py approve %s --by "..." --note "..."'
              % ' '.join(waiting), flush=True)
        sys.exit(4)
    print('frame gate: %d clip(s) approved and inside the palette rule' % len(clips), flush=True)


def pool_gate():
    """Denied slugs still sitting in the pool. Blocks the prep and names each one."""
    import backgrounds as b
    try:
        with open(POOL, encoding='utf-8') as fh:
            pool = json.load(fh)
    except (OSError, ValueError) as exc:
        return ['the pool at %s is unreadable (%s)' % (POOL, exc)]
    clips = pool['clips'] if isinstance(pool, dict) and 'clips' in pool else pool
    bad = []
    for c in clips:
        s = _slug(c)
        if s in b.MANUAL_DENY:
            bad.append('%s is denied in code and still in the pool' % s)
            continue
        toks = [t for t in s.split('-') if t in b.BANNED_TOKENS]
        if toks:
            bad.append('%s carries the banned word(s) %s and is still in the pool'
                       % (s, ', '.join(sorted(set(toks)))))
    return bad


def main(argv):
    if not argv or argv[0] not in ('pool', 'gate', 'approve'):
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == 'pool':
        bad = pool_gate()
        if bad:
            print('POOL BLOCKED')
            for b in bad:
                print('  ' + b)
            return 1
        print('pool clean: every slug in it is one the deny list allows')
        return 0
    if cmd == 'gate':
        gate(rest)
        return 0
    by, note, clips = None, '', []
    i = 0
    while i < len(rest):
        if rest[i] == '--by' and i + 1 < len(rest):
            by = rest[i + 1]
            i += 2
        elif rest[i] == '--note' and i + 1 < len(rest):
            note = rest[i + 1]
            i += 2
        else:
            clips.append(rest[i])
            i += 1
    if not clips or not by:
        print('usage: framecheck.py approve SLUG [SLUG ...] --by "who" --note "what was seen"')
        return 2
    rows = approve(clips, by, note)
    print('approved %d clip(s); %d on file' % (len(clips), len(rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
