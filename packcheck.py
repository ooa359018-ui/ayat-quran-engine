"""The picture check that belongs on the file that actually uploads.

Main, Dec 8 06:53: "the picture quality check belongs on the file that actually uploads, every
time, not only when the bitrate looks suspicious." A pack that is small enough and the right shape
can still throw the picture away - the first Al-Hadid pack was 864x486 at 131 kbps and turned the
lake into flat grey-green blocks, and nothing in the board would have stopped it.

How it measures: sample frames from the master and from the pack at the same timestamps, scale both
to the same size (the viewer's size, so an upscaled pack is judged as it will be seen), and compare
mean edge energy (the mean absolute Laplacian). Edge energy falls when blocks and banding eat the
detail, so the ratio pack/master is a direct measure of how much picture the pack kept.

The floor is measured, not guessed. On the real Al-Hadid long: the rejected pack scored 0.44, 0.68,
0.64 (mean 0.59) and the accepted one 0.69, 0.92, 0.84 (mean 0.82). The floor is 0.72 on the mean,
which the rejected pack fails and the accepted one passes with room.
"""
import json, subprocess, sys, tempfile

FLOOR = 0.72
SAMPLES = 3


def _duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


def _grey(path, t, w=1024, h=576):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', '%.3f' % t, '-i', path, '-frames:v', '1',
                          '-vf', 'scale=%d:%d,format=gray' % (w, h), '-f', 'rawvideo', '-'],
                         capture_output=True).stdout
    return raw


def _edge(raw, w=1024, h=576):
    if len(raw) < w * h:
        return None
    n = w * h
    px = raw[:n]
    tot, cnt = 0, 0
    for y in range(1, h - 1, 2):
        row = y * w
        for x in range(1, w - 1, 2):
            i = row + x
            tot += abs(4 * px[i] - px[i - 1] - px[i + 1] - px[i - w] - px[i + w])
            cnt += 1
    return tot / float(cnt) if cnt else None


def compare(master, upload, floor=FLOOR, samples=SAMPLES):
    """Compare the uploaded file against the master it was packed from."""
    if not (master and upload):
        return {'ok': None, 'why': 'no master or no pack to compare'}
    d = min(_duration(master), _duration(upload))
    if d < 5:
        return {'ok': None, 'why': 'too short to sample (%.1f s)' % d}
    times = [1.0, d / 2.0, max(1.0, d - 1.0)][:max(1, samples)]
    ratios = []
    for t in times:
        m, u = _edge(_grey(master, t)), _edge(_grey(upload, t))
        if not m:
            continue
        ratios.append(round(u / m, 3) if u is not None else 0.0)
    if not ratios:
        return {'ok': None, 'why': 'could not read frames from both files'}
    mean = sum(ratios) / len(ratios)
    ok = mean >= floor
    return {'ok': ok, 'ratio': round(mean, 3), 'samples': ratios, 'floor': floor,
            'why': ('the pack keeps %.2f of the master\'s detail (floor %.2f): blocks or banding '
                    'have eaten the picture, so repack with more bitrate' % (mean, floor))
            if not ok else 'the pack keeps %.2f of the master\'s detail (floor %.2f)' % (mean, floor)}


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    floor = FLOOR
    for x in sys.argv[1:]:
        if x.startswith('--floor='):
            floor = float(x.split('=', 1)[1])
    if len(a) < 2:
        raise SystemExit('usage: packcheck.py MASTER.mp4 UPLOAD.mp4 [--floor=0.72]')
    r = compare(a[0], a[1], floor=floor)
    print(json.dumps(r, indent=1))
    sys.exit(0 if r.get('ok') else 1)
