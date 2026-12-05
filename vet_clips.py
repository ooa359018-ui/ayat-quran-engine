# Vetting helpers for the background pool.
#
# The approved look is cinematic nature, and a slug cannot say whether a clip has walkers on a
# cliff path, a cable car or a roofline in silhouette. On Dec 5 four clips that read as "nature"
# in their names turned out to carry exactly that. These commands put the footage in front of a
# pair of eyes in one image, so vetting a fetch costs one look instead of a crawl through files.
#
#   python3 vet_clips.py --audit                  # pool slugs the guard refuses (should be none)
#   python3 vet_clips.py --sheet [--out F]        # contact sheet of every free clip
#   python3 vet_clips.py --clip SLUG [--times 1,5,9] [--bright]
#
# --bright lifts exposure, which is how the cliff path full of people showed itself: at the
# graded brightness it read as a dark coastal cliff.
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from backgrounds import D, POOL, BANNED_TOKENS, MANUAL_DENY, _banned, free_clips  # noqa: E402


def pool_clips():
    return json.load(open(POOL))['clips']


def audit():
    """Slugs in pool.json the guard would refuse, plus MANUAL_DENY entries no longer in the pool."""
    pool = pool_clips()
    bad = [c for c in pool if _banned(c) or c in MANUAL_DENY]
    for c in bad:
        print('refused  %s  (%s)' % (c, ', '.join(_banned(c)) or 'manual deny'))
    gone = sorted(c for c in MANUAL_DENY if c not in pool)
    for c in gone:
        print('stale    %s  (in MANUAL_DENY, not in pool)' % c)
    print('%d clip(s) in pool, %d free, %d refused' % (len(pool), len(free_clips()), len(bad)))
    return bad


def _frame(clip, t, out, w, bright=False):
    vf = 'scale=%d:-1' % w
    if bright:
        vf += ',eq=brightness=0.22:contrast=1.1:saturation=1.2'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', '%s/pool/%s.mp4' % (D, clip),
                    '-frames:v', '1', '-vf', vf, out], check=False)
    return os.path.exists(out)


def sheet(out='/downloads/clip_sheet.png', cols=5, tw=240, th=135):
    """One image with every free clip, numbered. The numbers are printed with the slugs."""
    from PIL import Image, ImageDraw
    clips = free_clips()
    rows = (len(clips) + cols - 1) // cols
    grid = Image.new('RGB', (cols * tw, rows * (th + 14)), 'black')
    d = ImageDraw.Draw(grid)
    tmp = '/tmp/vet_thumbs'
    os.makedirs(tmp, exist_ok=True)
    for i, c in enumerate(clips):
        f = '%s/%d.png' % (tmp, i)
        if _frame(c, 1.5, f, tw):
            grid.paste(Image.open(f), ((i % cols) * tw, (i // cols) * (th + 14)))
        d.text(((i % cols) * tw + 3, (i // cols) * (th + 14) + th + 1), str(i), fill='white')
    grid.save(out)
    print('wrote %s (%d clips)' % (out, len(clips)))
    for i, c in enumerate(clips):
        print('%3d  %s' % (i, c))
    return out


def strip(clip, times=(1, 5, 9), out=None, bright=False):
    """Frames from one clip side by side, for judging people, buildings and watermarks."""
    from PIL import Image
    out = out or '/downloads/vet_%s.png' % clip[:40]
    tmp = '/tmp/vet_strip'
    os.makedirs(tmp, exist_ok=True)
    ims = []
    for i, t in enumerate(times):
        f = '%s/%d.png' % (tmp, i)
        if _frame(clip, t, f, 480, bright=bright):
            ims.append(Image.open(f))
    assert ims, 'no frames decoded from %s (is it in %s/pool?)' % (clip, D)
    w = sum(i.width for i in ims)
    h = max(i.height for i in ims)
    canvas = Image.new('RGB', (w, h), 'black')
    x = 0
    for i in ims:
        canvas.paste(i, (x, 0))
        x += i.width
    canvas.save(out)
    print('wrote %s (%s, times %s%s)' % (out, clip, list(times), ', brightened' if bright else ''))
    return out


def main(argv):
    if '--audit' in argv:
        return 1 if audit() else 0
    if '--sheet' in argv:
        out = argv[argv.index('--out') + 1] if '--out' in argv else '/downloads/clip_sheet.png'
        sheet(out)
        return 0
    if '--clip' in argv:
        clip = argv[argv.index('--clip') + 1]
        times = (1, 5, 9)
        if '--times' in argv:
            times = tuple(float(t) for t in argv[argv.index('--times') + 1].split(','))
        strip(clip, times, bright='--bright' in argv)
        return 0
    print(__doc__ or 'usage: vet_clips.py --audit | --sheet | --clip SLUG [--times 1,5,9] [--bright]')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
