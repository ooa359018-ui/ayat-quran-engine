# Download the vetted background clips listed in pool.json into $AYAT_DIR/pool.
import json, os, urllib.request, concurrent.futures as cf
D = os.environ.get('AYAT_DIR', '/downloads/ayat') + '/pool'
os.makedirs(D, exist_ok=True)
def get(s):
    p = f'{D}/{s}.mp4'
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        return s
    req = urllib.request.Request(f'https://cdn.coverr.co/videos/{s}/1080p.mp4', headers={'User-Agent': 'Mozilla/5.0'})
    open(p, 'wb').write(urllib.request.urlopen(req, timeout=120).read())
    return s
with cf.ThreadPoolExecutor(6) as ex:
    for s in ex.map(get, json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pool.json')))['clips']):
        print('ok', s)
