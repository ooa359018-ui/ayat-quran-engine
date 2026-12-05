# Readability gate before posting: samples frames and flags any where the background
# is too bright for white text, or the first frame is nearly black.
# (Dead frames are caught exactly, not by sampling: build_surah refuses a timeline with more than
# one blank entry, see its blank-count assertion.)
#   python check_readability.py video.mp4 [samples=40]
import subprocess, sys
MAX_LUMA = 0.50   # mean luma above this makes white text hard to read
MAX_P95 = 0.82    # a small bright patch (sky, sunlit wall) behind the glyphs ruins contrast even
                  # when the band's mean stays low, so the 95th percentile is graded too
MIN_FIRST = 0.04  # first frame should not be pure black (bad thumbnail)

def dur(p):
    return float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p]))

def dims(p):
    o = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                 '-show_entries', 'stream=width,height', '-of', 'csv=p=0', p]).decode().strip()
    w, h = o.split(',')[:2]
    return int(w), int(h)


def band(p):
    """The crop the ayah words actually sit in. geom.py puts vertical text at 44% of the height
    and landscape text in the middle, so a fixed centre crop was grading the wrong pixels."""
    w, h = dims(p)
    if h > w:
        ch = int(h * 0.30)
        return 'crop=iw*0.9:%d:iw*0.05:%d' % (ch, int(h * 0.44) - ch // 2)
    ch = int(h * 0.55)
    return 'crop=iw*0.7:%d:iw*0.15:%d' % (ch, (h - ch) // 2)


def stats(p, t, crop=None):
    """Mean and 95th-percentile luma of the text band. The mean alone misses a bright patch."""
    crop = crop or band(p)
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.2f}', '-i', p, '-frames:v', '1',
                        '-vf', '%s,scale=32:32,format=gray' % crop, '-f', 'rawvideo', '-'], capture_output=True)
    px = sorted(b / 255 for b in r.stdout) if r.stdout else []
    if not px:
        return None
    return sum(px) / len(px), px[int(len(px) * 0.95) - 1]


def luma(p, t, crop=None):
    st = stats(p, t, crop)
    return st[0] if st else None

if __name__ == '__main__':
    p = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    d = dur(p); bad = []; crop = band(p)
    for i in range(n):
        t = d * (i + 0.5) / n
        st = stats(p, t, crop)
        if not st:
            continue
        mean, p95 = st
        if mean > MAX_LUMA or p95 > MAX_P95:
            bad.append((round(t, 1), round(mean, 2), round(p95, 2)))

    first = luma(p, 1.0)
    print(f'{p}: {d:.0f}s, bright frames {len(bad)}/{n}', bad[:8])
    if first is not None and first < MIN_FIRST:
        print('WARNING: first frame nearly black')
    sys.exit(1 if len(bad) > n * 0.1 else 0)
