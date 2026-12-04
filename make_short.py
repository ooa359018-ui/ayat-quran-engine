# One-command short (v2 style, fresh real-footage background):
#   python make_short.py SURAH NUM_AYAHS FIRST LAST TAG
# e.g. python make_short.py 93 11 1 5 s1  ->  /downloads/ayat/surah93/s1/short_s1.mp4
# Steps: fetch Abdul Basit ayah audio + text if missing, build frames/audio with build_surah.py,
# make a fresh never-used background (backgrounds.py), render, print path and length.
import os, sys, json, subprocess, urllib.request
S, N, A0, A1, TAG = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
D = os.environ.get('AYAT_DIR', '/downloads/ayat'); HERE = os.path.dirname(os.path.abspath(__file__))
M = f'{D}/surah{S}'; os.makedirs(M, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0'}
def get(url, path):
    open(path, 'wb').write(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read())
if not os.path.exists(f'{M}/t.json'):
    d = json.load(urllib.request.urlopen(urllib.request.Request(
        f'https://api.alquran.cloud/v1/surah/{S}/quran-uthmani', headers=UA), timeout=60))['data']['ayahs']
    json.dump({str(x['numberInSurah']): x['text'] for x in d}, open(f'{M}/t.json', 'w'), ensure_ascii=False)
for a in range(A0, A1 + 1):
    w = f'{M}/{a:03d}.wav'
    if not os.path.exists(w):
        mp3 = f'{M}/{a:03d}.mp3'
        get(f'https://everyayah.com/data/Abdul_Basit_Murattal_64kbps/{S:03d}{a:03d}.mp3', mp3)
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', mp3, '-ac', '1', '-ar', '16000', '-f', 'wav', w], check=True)
subprocess.run([sys.executable, f'{HERE}/build_surah.py', str(S), str(N), '0.3', str(A0), str(A1), TAG], check=True)
P = f'{M}/{TAG}'
T = json.load(open(f'{P}/tl.json'))['total']
sys.path.insert(0, HERE)
from backgrounds import make_background
ids = make_background(f'{P}/base.mp4', T + 2, f'short-{S}-{A0}-{A1}', n_clips=3)
F = T - 1
fc = ("[1:v]format=gray[m];[0:v]format=yuv420p[f];[f][m]alphamerge[fm];color=black:s=1024x576:r=30[bg];"
      "[bg][fm]overlay=18:21:format=auto,format=yuv420p[a];[2:v]fps=30,format=yuv420p[tx];"
      f"[a][tx]blend=all_mode=lighten,fade=t=in:st=0:d=0.4,fade=t=out:st={F}:d=1,format=yuv420p[v];"
      f"[3:a]afade=t=in:d=0.2,afade=t=out:st={F}:d=0.9,loudnorm=I=-15:TP=-1.5:LRA=11[au]")
out = f'{P}/short_{TAG}.mp4'
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-stream_loop', '-1', '-i', f'{P}/base.mp4', '-loop', '1', '-i', f'{P}/mask.png',
                '-f', 'concat', '-safe', '0', '-i', f'{P}/list.txt', '-i', f'{P}/audio.wav', '-filter_complex', fc,
                '-map', '[v]', '-map', '[au]', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '22', '-c:a', 'aac',
                '-b:a', '128k', '-movflags', '+faststart', '-t', str(T), out], check=True)
print(out, round(T, 1), 's', os.path.getsize(out), 'bytes', ids)
