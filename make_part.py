# Long-surah part: python make_part.py SURAH NUM_AYAHS FIRST LAST TAG [N_CLIPS] [--small]
# Builds the v2-style video for an ayah range with fresh backgrounds.
# Default encode is the quality one (crf 20, 24 fps, 160k stereo) because YouTube takes any size
# through the chunked in-page upload. --small keeps the old ~190 kbps mono encode for a target
# that really has a size cap.
import os, sys, json, subprocess
argv = [a for a in sys.argv[1:] if not a.startswith('--')]
SMALL = '--small' in sys.argv
S, N, A0, A1, TAG = int(argv[0]), int(argv[1]), int(argv[2]), int(argv[3]), argv[4]
NC = int(argv[5]) if len(argv) > 5 else 6
D = os.environ.get('AYAT_DIR', '/downloads/ayat'); HERE = os.path.dirname(os.path.abspath(__file__))
M = f'{D}/surah{S}'; P = f'{M}/{TAG}'
subprocess.run([sys.executable, f'{HERE}/build_surah.py', str(S), str(N), '0.3', str(A0), str(A1), TAG], check=True)
T = json.load(open(f'{P}/tl.json'))['total']
sys.path.insert(0, HERE)
from backgrounds import make_background
import render as R
ids = make_background(f'{P}/base.mp4', T + 2, f'{TAG}-{S}-{A0}-{A1}', n_clips=NC)
out = f'{P}/small.mp4'
if SMALL:
    R.render(P, out, T, fps=24, bitrate='190k', audio_bitrate='64k', channels=1)
else:
    R.render(P, out, T, fps=24, crf=20, audio_bitrate='160k', channels=2)
R.verify(out, T)
R.gate(out, samples=30)
print(R.summary(out, T, ids, 24))
print(out, round(T, 1), 's', os.path.getsize(out), 'bytes', ids, flush=True)
