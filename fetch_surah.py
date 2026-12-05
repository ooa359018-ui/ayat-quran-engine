# python fetch_surah.py SURAH NUM_AYAHS : fetch Abdul Basit audio + text for a whole surah.
# Audio is the 192 kbps Murattal set at 44.1 kHz mono (AYAT_AUDIO_DIR / AYAT_SR override it), the
# same chain make_short.py uses, so long videos are not stuck on the old 64 kbps / 16 kHz source.
import os, sys
# queue.py in this repo shadows the stdlib queue that concurrent.futures imports, so running from
# the repo directory failed every fetch with "module 'queue' has no attribute 'SimpleQueue'"
# (Yasin, Dec 5). Load the real one first with this directory off the path, then put the path back.
_here = os.path.dirname(os.path.abspath(__file__))
_path = list(sys.path)
sys.path[:] = [p for p in sys.path if os.path.abspath(p or '.') != _here]
import queue as _stdlib_queue  # noqa: F401
sys.path[:] = _path
import json, urllib.request, subprocess, concurrent.futures as cf
S, N = int(sys.argv[1]), int(sys.argv[2]); D = os.environ.get('AYAT_DIR', '/downloads/ayat'); M = f'{D}/surah{S}'; os.makedirs(M, exist_ok=True)
SRC = os.environ.get('AYAT_AUDIO_DIR', 'Abdul_Basit_Murattal_192kbps')
SR = int(os.environ.get('AYAT_SR', '44100'))
import wave
UA = {'User-Agent': 'Mozilla/5.0'}
def g(u, p): open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read())
if not os.path.exists(f'{M}/t.json'):
    d = json.load(urllib.request.urlopen(urllib.request.Request(f'https://api.alquran.cloud/v1/surah/{S}/quran-uthmani', headers=UA), timeout=60))['data']['ayahs']
    json.dump({str(x['numberInSurah']): x['text'] for x in d}, open(f'{M}/t.json', 'w'), ensure_ascii=False)
def rate(p):
    try:
        with wave.open(p) as wv:
            return wv.getframerate()
    except Exception:
        return 0


def one(a):
    w = f'{M}/{a:03d}.wav'
    if rate(w) != SR:
        m = f'{M}/{a:03d}.mp3'
        if not os.path.exists(m) or os.path.getsize(m) < 2000:
            g(f'https://everyayah.com/data/{SRC}/{S:03d}{a:03d}.mp3', m)
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', m, '-ac', '1', '-ar', str(SR),
                        '-f', 'wav', w], check=True)
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(one, range(1, N + 1)))
