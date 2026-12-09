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
import shutil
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


SCAN_POINTS = (0.15, 0.40, 0.65, 0.90)


def scan_set(clips, build_dir=None):
    """Sample every clip in a set and store the result with the set.

    Main, Dec 6: "Every clip in a long's set gets a frame scan at 3-4 points before the set is
    locked, not just the pick, and the scan is stored with the set so nobody has to redo it."
    The reason is the third day running that a slug lied: the man fishing on the rocks was clip 5
    of a six-clip long, and only the pick had ever been looked at.

    The scan is evidence for the human look, not a substitute for it. It writes, next to the set:
      frame_scan.json   per clip: the clip's length, its sha1, and the four sample times
      frame_scan.jpg    every clip on one sheet, one row each, four points across
      scan_<slug>.jpg   one clip on its own sheet, for a closer look
    """
    import hashlib
    outdir = build_dir or SHEETS
    os.makedirs(outdir, exist_ok=True)
    rows, sheets = {}, []
    for c in clips:
        p = _clip_path(c)
        if not os.path.exists(p):
            rows[c] = {'error': 'no file at %s' % p}
            continue
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                            '-of', 'csv=p=0', p], capture_output=True, text=True)
        try:
            d = float((r.stdout or '').strip())
        except ValueError:
            d = 0.0
        h = hashlib.sha1(open(p, 'rb').read()).hexdigest()[:12]
        times = [max(0.0, min(d - 0.1, d * f)) for f in SCAN_POINTS] if d else [0.0]
        one = os.path.join(outdir, 'scan_%s.jpg' % c)
        inputs, filters = [], []
        for k, t in enumerate(times):
            inputs += ['-ss', '%.2f' % t, '-i', p]
            filters.append('[%d:v]scale=320:-1[v%d]' % (k, k))
        stack = ''.join('[v%d]' % i for i in range(len(filters)))
        cmd = (['ffmpeg', '-v', 'error'] + inputs +
               ['-filter_complex', ';'.join(filters) + ';' + stack + 'hstack=%d' % len(filters),
                '-frames:v', '1', '-y', one])
        ok = subprocess.run(cmd, capture_output=True).returncode == 0
        bright, warm, glare = look_stats(c)
        rows[c] = {'clip_seconds': round(d, 2), 'sha1': h,
                   'points': [round(t, 2) for t in times],
                   'bright_share': None if bright is None else round(bright, 3),
                   'warm_share': None if warm is None else round(warm, 3),
                   'glare_share': None if glare is None else round(glare, 3),
                   'sheet': os.path.basename(one) if ok else None}
        if ok:
            sheets.append(one)
    rec = {'scanned_at': datetime.now().astimezone().isoformat(timespec='seconds'),
           'points': list(SCAN_POINTS), 'set': list(clips), 'clips': rows}
    where = os.path.join(outdir, 'frame_scan.json')
    with open(where, 'w', encoding='utf-8') as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=1)
    whole = os.path.join(outdir, 'frame_scan.jpg')
    if len(sheets) == 1:
        # vstack needs two inputs, and a one-clip set is the whole sheet anyway.
        shutil.copyfile(sheets[0], whole)
    elif sheets:
        inputs = []
        for f in sheets:
            inputs += ['-i', f]
        cmd = (['ffmpeg', '-v', 'error'] + inputs + ['-filter_complex',
               ''.join('[%d:v]' % i for i in range(len(sheets)))
               + 'vstack=%d' % len(sheets), '-frames:v', '1', '-y', whole])
        subprocess.run(cmd, capture_output=True)
    print('frame scan: %d clip(s) x %d point(s), stored at %s'
          % (len(rows), len(SCAN_POINTS), where), flush=True)
    return rec


def look_stats(clip):
    """(bright, warm, glare) shares over six frames: a pale field, warmth, a blown highlight.

    Main's house look, Dec 6: cool and muted, the words are the colour. Measured rather than
    argued about, because the two clips that broke it (white flowers on blue, an orange autumn
    forest) both passed the red tripwire and both looked fine on a slug.
    """
    p = _clip_path(clip)
    if not os.path.exists(p):
        return None, None, None
    out = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-vf', 'fps=1/3,scale=64:36',
                          '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], capture_output=True)
    if out.returncode != 0 or not out.stdout:
        return None, None, None
    size, data = 64 * 36 * 3, out.stdout
    n = len(data) // size
    if not n:
        return None, None, None
    bright = warm = glare = 0
    total = 0
    lower_from = 36 // 3            # the lower two thirds of a 36-pixel frame
    for f in range(n):
        buf = data[f * size:(f + 1) * size]
        for i in range(0, size, 3):
            r, g, b = buf[i] / 255.0, buf[i + 1] / 255.0, buf[i + 2] / 255.0
            mx, mn = max(r, g, b), min(r, g, b)
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            total += 1
            if luma > 0.82:
                bright += 1
            if luma > 0.95 and (i // 3) // 64 >= lower_from:
                # Main, Dec 6: a large area near clipping white in the lower two thirds is a
                # refusal, same class as the pale field. Sun glare across water is the case.
                glare += 1
            sat = 0 if mx <= 0 else (mx - mn) / mx
            if sat > 0.35 and mx == r and r > b and (g - b) > 0.02:
                warm += 1
    if not total:
        return None, None, None
    return bright / float(total), warm / float(total), glare / float(total)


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


REFUSAL_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pool_refusals.json')


def _refusal_cache_load():
    try:
        return json.load(open(REFUSAL_CACHE, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def refusal(clip):
    """Why this clip may not be rendered at all, or None when it may.

    The same rules gate() enforces, exposed so the picker can use them too. It has to: a clip the
    gate refuses but the reservation keeps handing back is a video that can never build. That
    happened twice on Dec 6, once with a deny and once with a palette break, so the refusal now
    lives in one function and both callers ask it.

    Cached by slug in pool_refusals.json (Main, Dec 9 19:15: "compute each clip's look verdict once,
    store it by slug, and reuse it"). palette_break decodes the clip, which is the expensive half of
    a pick, and it was re-run on the same unchanged file on every attempt - five builds on Dec 9
    never got past the pick because of it. Same guard, same frames, same answer, paid for once.
    The key carries size and mtime so a replaced file is judged again; a transient ffmpeg failure
    ('ffmpeg could not read') is never cached, so a hiccup cannot become a permanent refusal.
    """
    import backgrounds as b
    if clip in b.MANUAL_DENY:
        return 'denied in code since it was picked'
    toks = [t for t in clip.split('-') if t in b.BANNED_TOKENS]
    if toks:
        return 'carries the banned word(s) %s' % ', '.join(sorted(set(toks)))
    p = _clip_path(clip)
    if not os.path.exists(p):
        return 'no file at %s' % p
    try:
        st = os.stat(p)
        size, mtime = st.st_size, int(st.st_mtime)
    except OSError:
        size = mtime = None
    if size is not None:
        got = _refusal_cache_load().get(clip)
        if isinstance(got, dict) and got.get('size') == size and got.get('mtime') == mtime:
            return got.get('why')
    broken, detail = palette_break(p)
    if broken is None:
        return detail
    why = 'palette break - %s' % detail if broken else None
    if size is not None:
        cache = _refusal_cache_load()
        cache[clip] = {'why': why, 'size': size, 'mtime': mtime,
                       'at': datetime.now().strftime('%Y-%m-%dT%H:%M')}
        try:
            json.dump(cache, open(REFUSAL_CACHE, 'w', encoding='utf-8'), ensure_ascii=False,
                      indent=1, sort_keys=True)
        except OSError:
            pass
    return why


def gate(clips, build_dir=None):
    """Refuse to render on a palette break, and refuse to render footage nobody has looked at.

    Exits the build with the sheet path, so the pick is preserved and the next run resumes rather
    than picking again.
    """
    problems = []
    for c in clips:
        # A pick can outlive the deny that follows it: base_ids.json is cached, so a clip denied
        # after the pick would otherwise be rendered from cache without anyone looking again.
        why = refusal(c)
        if why:
            problems.append('%s: %s' % (c, why))
    if problems:
        print('FRAME GATE REFUSED:', flush=True)
        for p in problems:
            print('  ' + p, flush=True)
        sys.exit(3)
    # Every clip in the set is scanned and the scan is stored with the set before any look is
    # recorded: the man fishing was clip 5 of a six-clip long, and only the pick had been looked at.
    stale = True
    if build_dir:
        try:
            rec = json.load(open(os.path.join(build_dir, 'frame_scan.json'), encoding='utf-8'))
            # A scan has to name the set it scanned. The first version only wrote a file, so a
            # re-picked set inherited the previous set's scan and the gate said "waiting for a
            # look" over pictures nobody had been shown. Same rule as the render segments: anything
            # cached by name carries the identity of what it was built from.
            stale = rec.get('set') != list(clips)
        except Exception:
            stale = True
        if stale:
            scan_set(clips, build_dir)
    rows = _approvals()
    waiting = [c for c in clips if not rows.get(c, {}).get('ok')]
    if waiting:
        out = sheet(clips, os.path.join(build_dir, 'pick_sheet.jpg') if build_dir else None)
        if out is None and build_dir:
            # Eighteen frames in one hstack is a command ffmpeg can refuse; the set scan is a
            # vstack of the per-clip sheets and shows the same frames, so it stands in rather than
            # leaving the gate with nothing to point at.
            cand = os.path.join(build_dir, 'frame_scan.jpg')
            out = cand if os.path.exists(cand) else None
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
