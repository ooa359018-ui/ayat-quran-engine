# Long-surah part: python make_part.py SURAH NUM_AYAHS FIRST LAST TAG [N_CLIPS]
# Builds the v2-style video for an ayah range with fresh backgrounds, encoded small (<25 MB for ~13 min) for browser upload.
import os, sys, json, subprocess
S, N, A0, A1, TAG = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
NC = int(sys.argv[6]) if len(sys.argv) > 6 else 6
D = os.environ.get('AYAT_DIR', '/downloads/ayat'); HERE = os.path.dirname(os.path.abspath(__file__))
M = f'{D}/surah{S}'; P = f'{M}/{TAG}'
subprocess.run([sys.executable, f'{HERE}/build_surah.py', str(S), str(N), '0.3', str(A0), str(A1), TAG], check=True)
T = json.load(open(f'{P}/tl.json'))['total']
sys.path.insert(0, HERE)
from backgrounds import make_background
ids = make_background(f'{P}/base.mp4', T + 2, f'{TAG}-{S}-{A0}-{A1}', n_clips=NC)
F = T - 1
fc = ("[1:v]format=gray[m];[0:v]format=yuv420p[f];[f][m]alphamerge[fm];color=black:s=1024x576:r=24[bg];"
      "[bg][fm]overlay=18:21:format=auto,format=yuv420p[a];[2:v]fps=24,format=yuv420p[tx];"
      f"[a][tx]blend=all_mode=lighten,fade=t=in:st=0:d=0.4,fade=t=out:st={F}:d=1,format=yuv420p[v];"
      f"[3:a]afade=t=in:d=0.2,afade=t=out:st={F}:d=0.9,loudnorm=I=-15:TP=-1.5:LRA=11[au]")
out = f'{P}/small.mp4'
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-stream_loop', '-1', '-i', f'{P}/base.mp4', '-loop', '1', '-i', f'{P}/mask.png',
                '-f', 'concat', '-safe', '0', '-i', f'{P}/list.txt', '-i', f'{P}/audio.wav', '-filter_complex', fc,
                '-map', '[v]', '-map', '[au]', '-c:v', 'libx264', '-preset', 'veryfast', '-b:v', '190k', '-maxrate', '260k', '-bufsize', '600k',
                '-r', '24', '-c:a', 'aac', '-b:a', '64k', '-ac', '1', '-movflags', '+faststart', '-t', str(T), out], check=True)
print(out, round(T, 1), 's', os.path.getsize(out), 'bytes', ids, flush=True)
