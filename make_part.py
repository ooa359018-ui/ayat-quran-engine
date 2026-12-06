# Long-surah part: python make_part.py SURAH NUM_AYAHS FIRST LAST TAG [N_CLIPS] [--small]
# Builds the v2-style video for an ayah range with fresh backgrounds.
# Default encode is the quality one (crf 20, 24 fps, 160k stereo) because YouTube takes any size
# through the chunked in-page upload. --small keeps the old ~190 kbps mono encode for a target
# that really has a size cap.
import os, sys, json, subprocess
argv = [a for a in sys.argv[1:] if not a.startswith('--')]
SMALL = '--small' in sys.argv
# The basmala is cut by aaqib_prepare and belongs to a chapter build; a part on the everyayah path
# has no slice for it and says so rather than letting the builder refuse in the middle of a render.
BAS = ['--basmala'] if '--basmala' in sys.argv else ['--no-basmala']
S, N, A0, A1, TAG = int(argv[0]), int(argv[1]), int(argv[2]), int(argv[3]), argv[4]
NC = int(argv[5]) if len(argv) > 5 else 6
D = os.environ.get('AYAT_DIR', '/downloads/ayat'); HERE = os.path.dirname(os.path.abspath(__file__))
M = f'{D}/surah{S}'; P = f'{M}/{TAG}'
# A full surah is 10-15 minutes of video: prep alone is minutes of frame and audio work, and a
# build that dies at the render stage used to start over from prep on the next attempt. Both the
# prep and the background are reused when they are newer than the source audio; delete the tag
# directory to force a rebuild. Same rule as make_short.py.
def _newest_source():
    srcs = [f'{M}/{i:03d}.wav' for i in range(A0, A1 + 1)]
    return max([os.path.getmtime(x) for x in srcs if os.path.exists(x)] or [0])


def _prep_ready():
    need = [f'{P}/tl.json', f'{P}/audio.wav', f'{P}/list.txt']
    if not all(os.path.exists(p) for p in need):
        return False
    newest = _newest_source()
    return all(os.path.getmtime(p) > newest for p in need)


def _base_ready():
    b = f'{P}/base.mp4'
    return (os.path.exists(b) and os.path.getsize(b) > 0
            and os.path.getmtime(b) > os.path.getmtime(f'{P}/audio.wav')
            and os.path.exists(f'{P}/base_ids.json'))


if _prep_ready():
    print('prep cached, rendering only:', P, flush=True)
else:
    subprocess.run([sys.executable, f'{HERE}/build_surah.py', str(S), str(N), '0.3', str(A0), str(A1), TAG] + BAS, check=True)
T = json.load(open(f'{P}/tl.json'))['total']
sys.path.insert(0, HERE)
from backgrounds import make_background
import render as R

# A finished build is finished. Without this, re-running the command on a surah that already
# has its master starts the render over at segment 0: on Dec 5 that happened to a 571 s
# Ar-Rahman master that was already correct and shipped. AYAT_FORCE=1 rebuilds anyway.
out = f'{P}/small.mp4'


def _landscape(f):
    """The long's master is 16:9; a portrait file in that slot is a leftover from another build.

    Same reason as the short's shape check: a duration match alone would keep a file of the wrong
    shape, and the browser copy built from it would carry the wrong shape to the platform.
    """
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height', '-of', 'csv=p=0', f], capture_output=True, text=True)
    try:
        w, h = [int(x) for x in (r.stdout or '').strip().split(',')]
    except ValueError:
        return False
    return w > h


def _finished(path, want):
    """Is that master really finished? A truncated file raises on probe, and a probe that raises
    must not stop the build: it means the file is not the finished article, so render it again."""
    try:
        return abs(R.duration(path) - want) <= 0.5 and _landscape(path)
    except Exception:
        print('existing master is unreadable - rendering again', flush=True)
        return False


if (os.path.exists(out) and not os.environ.get('AYAT_FORCE') and _finished(out, T)):
    ids0 = []
    if os.path.exists(f'{P}/base_ids.json'):
        ids0 = json.load(open(f'{P}/base_ids.json'))['ids']
    print('already rendered: %s (%.1f s of %.1f s) - set AYAT_FORCE=1 to rebuild'
          % (out, R.duration(out), T), flush=True)
    print(R.summary(out, T, ids0, 24))
    sys.exit(0)
if _base_ready():
    ids = json.load(open(f'{P}/base_ids.json'))['ids']
    print('background cached:', f'{P}/base.mp4', ids, flush=True)
else:
    ids = make_background(f'{P}/base.mp4', T + 2, f'{TAG}-{S}-{A0}-{A1}', n_clips=NC)
    json.dump({'ids': ids}, open(f'{P}/base_ids.json', 'w'))
out = f'{P}/small.mp4'
# Same resumable chain as the shorts: a 13-minute surah never fits one call, and a killed render
# leaves a file that plays and is short. Run the command again to continue where it stopped.
budget = float(os.environ['AYAT_RENDER_BUDGET']) if os.environ.get('AYAT_RENDER_BUDGET') else None
seg = float(os.environ.get('AYAT_SEG', '90'))
if SMALL:
    res = R.render_split(P, out, T, seg=seg, fps=24, bitrate='190k', audio_bitrate='64k',
                         channels=1, budget=budget)
else:
    res = R.render_split(P, out, T, seg=seg, fps=24, crf=20, audio_bitrate='160k',
                         channels=2, budget=budget)
if res is None:
    print('render not finished: run the same command again to continue', flush=True)
    sys.exit(3)
R.verify(out, T)
R.gate(out, samples=30)
print(R.summary(out, T, ids, 24))
print(out, round(T, 1), 's', os.path.getsize(out), 'bytes', ids, flush=True)
