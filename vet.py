# Look at new background candidates before any of them reaches a video.
#
#   python3 fetch_pool.py --discover        # writes pool_candidates.json
#   python3 vet.py --sheet [--limit 24]     # downloads them, writes /downloads/pool_sheet.png
#   python3 vet.py --keep 0,3,4 --reject 1,2,5
#
# Two sheets are written from the same frames: pool_sheet.png as the clip will look in a video,
# and pool_sheet_bright.png with the shadows lifted. A cliff path crowded with walkers read as an
# empty dark coastal cliff at graded brightness on Dec 5, so the tile has to be looked at both
# ways before it is called nature. The bright sheet is the second look, not a replacement.
#
# The sheet numbers every tile so the decision is "keep tile 4", not "keep the foggy one". Keep
# appends to pool.json and leaves the mp4 in place; reject deletes the file. Slugs already in the
# pool are ignored, so running the same decisions twice is harmless. The rule the sheet exists
# for: no people, no watermark, no holiday or city-lights content, and the frame must leave white
# Arabic readable.
import json, os, subprocess, sys
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(HERE, 'pool.json')
CAND = os.path.join(HERE, 'pool_candidates.json')
INDEX = '/tmp/ayat_vet_index.json'
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
SHEET = '/downloads/pool_sheet.png'
TILE = (320, 180)


def download(slug):
    p = f'{D}/pool/{slug}.mp4'
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        return p
    os.makedirs(os.path.dirname(p), exist_ok=True)
    from backgrounds import clip_url
    r = subprocess.run(['curl', '-sfL', '-A', 'Mozilla/5.0', '-o', p, clip_url(slug)],
                       capture_output=True)
    return p if r.returncode == 0 and os.path.exists(p) and os.path.getsize(p) > 100000 else None


def sheet(limit):
    cand = json.load(open(CAND))['candidates']
    pool = json.load(open(POOL))
    # The slug guard and the eyeball list decide before any download: a clip already rejected
    # (or refused by the name guard) must not come back as a candidate just because it left the pool.
    from backgrounds import _banned, denied_slugs
    cand = [s for s in cand if s not in pool['clips'] and not _banned(s)
            and s not in denied_slugs()][:limit]
    if not cand:
        print('no new candidates: run fetch_pool.py --discover')
        return 1
    tiles, bright, index = [], [], {}
    for i, s in enumerate(cand):
        p = download(s)
        if not p:
            print('skip (download failed)', s)
            continue
        out = f'/tmp/vet_{i:02d}.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '4', '-i', p, '-frames:v', '1',
                        '-vf', 'scale=%d:%d' % TILE, out], capture_output=True)
        if not os.path.exists(out):
            continue
        im = Image.open(out).convert('RGB')
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 26, 18], fill=(0, 0, 0))
        d.text((6, 4), str(i), fill=(255, 255, 255))
        tiles.append(im)
        ob = f'/tmp/vet_{i:02d}_b.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '4', '-i', p, '-frames:v', '1',
                        '-vf', 'scale=%d:%d,eq=brightness=0.22:contrast=1.1' % TILE, ob],
                       capture_output=True)
        if os.path.exists(ob):
            imb = Image.open(ob).convert('RGB')
            db = ImageDraw.Draw(imb)
            db.rectangle([0, 0, 26, 18], fill=(0, 0, 0))
            db.text((6, 4), str(i), fill=(255, 255, 255))
            bright.append(imb)
        index[str(i)] = s
    if not tiles:
        print('nothing downloaded'); return 1
    cols = 6
    def grid(ims, path):
        rows = (len(ims) + cols - 1) // cols
        sh = Image.new('RGB', (cols * (TILE[0] + 10) + 10, rows * (TILE[1] + 10) + 10), (25, 25, 25))
        for k, im in enumerate(ims):
            sh.paste(im, (10 + (k % cols) * (TILE[0] + 10), 10 + (k // cols) * (TILE[1] + 10)))
        sh.save(path)
        return path
    grid(tiles, SHEET)
    if bright:
        grid(bright, SHEET.replace('.png', '_bright.png'))
    json.dump(index, open(INDEX, 'w'), indent=1)
    print('%d tile(s) -> %s%s' % (len(tiles), SHEET,
          ' and ' + SHEET.replace('.png', '_bright.png') if bright else ''))
    for k in sorted(index, key=int):
        print(' %-3s %s' % (k, index[k]))
    return 0


def _deny(slug):
    """Record a rejected clip twice: in backgrounds.MANUAL_DENY (the readable record) and in the
    durable denied.json beside the pool, which a git reset cannot erase."""
    import datetime
    from backgrounds import deny_durable
    deny_durable(slug)
    path = os.path.join(HERE, 'backgrounds.py')
    lines = open(path).read().split('\n')
    start = next(i for i, l in enumerate(lines) if l.startswith('MANUAL_DENY = {'))
    end = next(i for i, l in enumerate(lines[start:], start) if l.rstrip() == '}')
    if any(("'" + slug + "'") in l for l in lines[start:end]):
        return False
    last = max(i for i, l in enumerate(lines[start:end], start) if l.strip().startswith("'"))
    line = "    '%s',  # rejected on a contact sheet %s" % (slug, datetime.date.today().isoformat())
    lines.insert(last + 1, line)
    open(path, 'w').write('\n'.join(lines))
    return True


def apply(keep, reject):
    if not os.path.exists(INDEX):
        print('no sheet index: run --sheet first'); return 1
    index = json.load(open(INDEX))
    pool = json.load(open(POOL))
    have = set(pool['clips'])
    added = 0
    for k in keep:
        s = index.get(str(k))
        if not s:
            print('unknown tile', k); continue
        from backgrounds import _banned, denied_slugs
        if _banned(s) or s in denied_slugs():
            print('refused %s: the guard or MANUAL_DENY already rejected it' % s); continue
        if s in have:
            print('already in pool', s); continue
        pool['clips'].append(s); have.add(s); added += 1
    denied = 0
    for k in reject:
        s = index.get(str(k))
        if not s:
            print('unknown tile', k); continue
        p = f'{D}/pool/{s}.mp4'
        if os.path.exists(p):
            os.remove(p)
        # A rejected clip must never come back as a candidate on the next sheet, so the reject
        # also lands in backgrounds.MANUAL_DENY. Decided by eye on a contact sheet, so the line
        # says so and carries the date; the reason is added by hand if it is not obvious.
        if _deny(s):
            denied += 1
        print('rejected', s)
    if added:
        json.dump(pool, open(POOL, 'w'), indent=1)
        open(POOL, 'a').write('\n')
    print('%d added, pool now %d clips, %d newly denied' % (added, len(pool['clips']), denied))
    return 0


def main(argv):
    if '--sheet' in argv:
        lim = 24
        if '--limit' in argv:
            lim = int(argv[argv.index('--limit') + 1])
        return sheet(lim)
    if '--keep' in argv or '--reject' in argv:
        keep = [x for x in (argv[argv.index('--keep') + 1].split(',') if '--keep' in argv else []) if x]
        rej = [x for x in (argv[argv.index('--reject') + 1].split(',') if '--reject' in argv else []) if x]
        return apply(keep, rej)
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
