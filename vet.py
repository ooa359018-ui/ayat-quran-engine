# Look at new background candidates before any of them reaches a video.
#
#   python3 fetch_pool.py --discover        # writes pool_candidates.json
#   python3 vet.py --sheet [--limit 24]     # downloads them, writes /downloads/pool_sheet.png
#   python3 vet.py --keep 0,3,4 --reject 1,2,5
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
    r = subprocess.run(['curl', '-sfL', '-A', 'Mozilla/5.0', '-o', p,
                        f'https://cdn.coverr.co/videos/{slug}/1080p.mp4'], capture_output=True)
    return p if r.returncode == 0 and os.path.exists(p) and os.path.getsize(p) > 100000 else None


def sheet(limit):
    cand = json.load(open(CAND))['candidates']
    pool = json.load(open(POOL))
    cand = [s for s in cand if s not in pool['clips']][:limit]
    if not cand:
        print('no new candidates: run fetch_pool.py --discover')
        return 1
    tiles, index = [], {}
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
        index[str(i)] = s
    if not tiles:
        print('nothing downloaded'); return 1
    cols = 6
    rows = (len(tiles) + cols - 1) // cols
    sh = Image.new('RGB', (cols * (TILE[0] + 10) + 10, rows * (TILE[1] + 10) + 10), (25, 25, 25))
    for k, im in enumerate(tiles):
        sh.paste(im, (10 + (k % cols) * (TILE[0] + 10), 10 + (k // cols) * (TILE[1] + 10)))
    sh.save(SHEET)
    json.dump(index, open(INDEX, 'w'), indent=1)
    print('%d tile(s) -> %s' % (len(tiles), SHEET))
    for k in sorted(index, key=int):
        print(' %-3s %s' % (k, index[k]))
    return 0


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
        if s in have:
            print('already in pool', s); continue
        pool['clips'].append(s); have.add(s); added += 1
    for k in reject:
        s = index.get(str(k))
        if not s:
            print('unknown tile', k); continue
        p = f'{D}/pool/{s}.mp4'
        if os.path.exists(p):
            os.remove(p)
        print('rejected', s)
    if added:
        json.dump(pool, open(POOL, 'w'), indent=1)
        open(POOL, 'a').write('\n')
    print('%d added, pool now %d clips' % (added, len(pool['clips'])))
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
