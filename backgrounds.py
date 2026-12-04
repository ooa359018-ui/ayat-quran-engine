# Fresh real-footage backgrounds for the ayat engine.
# Target look (@abo.3aid): cinematic nature / architecture stock footage with a muted, moody grade.
# Rule (user, Dec 4): every video gets backgrounds that no earlier video used.
#
#   from backgrounds import make_background
#   ids = make_background('/path/out.mp4', duration_s, 'video-name', n_clips=3)
#
# Clips come from pool.json (fetch them with fetch_pool.py). Every clip is used by at most
# one video; used clips are recorded in backgrounds_used.json. A video built from several
# clips cuts between them and ping-pongs (forward then reverse) each clip so loops are smooth.
import json, os, subprocess, datetime, tempfile, math

HERE = os.path.dirname(os.path.abspath(__file__))
REG = os.path.join(HERE, 'backgrounds_used.json')
POOL = os.path.join(HERE, 'pool.json')
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
W, H = 988, 534
GRADE = ("eq=brightness=-0.05:contrast=1.06:saturation=0.72,"
         "colorbalance=bs=0.10:gs=0.04,colortemperature=6300")


def _load():
    return json.load(open(REG)) if os.path.exists(REG) else {'used': []}


def pick(video_name, n):
    reg = _load()
    used = {u['clip'] for u in reg['used']}
    free = [c for c in json.load(open(POOL))['clips'] if c not in used]
    if len(free) < n:
        raise RuntimeError(f'background pool exhausted: {len(free)} unused clips left, need {n}. '
                           'Add vetted clips to pool.json (see README).')
    # deterministic but spread out: take every k-th unused clip so neighbours differ in scene
    step = max(1, len(free) // n)
    chosen = [free[i * step] for i in range(n)]
    for c in chosen:
        reg['used'].append({'clip': c, 'video': video_name, 'date': datetime.date.today().isoformat()})
    json.dump(reg, open(REG, 'w'), indent=1)
    return chosen


TARGET_LUMA = 0.22  # white Arabic text must stay readable: darken bright clips down to this mean


def _mean_luma(src):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', '2', '-i', src, '-frames:v', '1',
                        '-vf', 'scale=1:1,format=gray', '-f', 'rawvideo', '-'],
                       capture_output=True, check=True)
    return r.stdout[0] / 255.0 if r.stdout else 0.3


def _segment(clip, out, grade, maxlen=10):
    src = f'{D}/pool/{clip}.mp4'
    k = min(1.0, TARGET_LUMA / max(_mean_luma(src), 0.01))
    parts = ([GRADE] if grade else []) + ([f"lutyuv=y=val*{k:.3f}"] if k < 0.999 else [])
    g = (','.join(parts) + ',') if parts else ''
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,{g}"
          "format=yuv420p,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0")
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-t', str(maxlen), '-i', src, '-vf', vf,
                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', out], check=True)


def make_background(out, duration, video_name, n_clips=3, grade=True):
    """Pick unused clips, build one background video of `duration` s at `out`. Returns clip ids."""
    clips = pick(video_name, n_clips)
    tmp = tempfile.mkdtemp()
    share = duration / n_clips
    pieces = []
    for i, c in enumerate(clips):
        seg = f'{tmp}/seg{i}.mp4'
        _segment(c, seg, grade)
        piece = f'{tmp}/piece{i}.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-stream_loop', '-1', '-i', seg,
                        '-t', f'{share:.3f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                        '-pix_fmt', 'yuv420p', piece], check=True)
        pieces.append(piece)
    lst = f'{tmp}/list.txt'
    open(lst, 'w').write(''.join(f"file '{p}'\n" for p in pieces))
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', out], check=True)
    return clips


if __name__ == '__main__':
    import sys
    # usage: backgrounds.py OUT SECONDS NAME [N_CLIPS]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    print(make_background(sys.argv[1], float(sys.argv[2]), sys.argv[3], n))
