# Download the vetted background clips listed in pool.json into $AYAT_DIR/pool.
#
#   python3 fetch_pool.py                 # download every clip in pool.json
#   python3 fetch_pool.py --discover      # find NEW candidates and write pool_candidates.json
#
# Discovery reads coverr's search pages (their HTML carries the cdn URLs even though the page is
# JS-rendered) and keeps only clips whose slug looks like nature with nobody in it. Candidates are
# never added to pool.json automatically: vet.py puts them on a contact sheet first, because the
# only reliable test for "people, a watermark, or a city at night" is looking at the frames.
import os, sys
# queue.py in this repo shadows the stdlib queue that concurrent.futures imports; see fetch_surah.py.
_here = os.path.dirname(os.path.abspath(__file__))
_path = list(sys.path)
sys.path[:] = [p for p in sys.path if os.path.abspath(p or '.') != _here]
import queue as _stdlib_queue  # noqa: F401
sys.path[:] = _path
import json, re, urllib.parse, urllib.request, concurrent.futures as cf

QUERIES = ['misty forest', 'mountain lake', 'desert dunes', 'ocean waves', 'rain leaves',
           'clouds timelapse', 'night sky stars', 'river stream', 'snow forest', 'waterfall',
           'green valley', 'foggy mountains', 'sunrise sea', 'pine forest',
           # added Dec 5: the first fourteen queries were mined out (54 of the 56 candidates they
           # returned were already rejected), so the pool needs searches that surface other clips
           'lake reflection', 'autumn forest', 'moss rocks', 'sea cliffs', 'meadow grass',
           'forest sun rays', 'desert rocks', 'snow mountains', 'island coast', 'rain forest',
           'cloudy mountains', 'turquoise water', 'golden grass', 'tree canopy', 'stormy sea',
           # added Dec 6: the pool is at 33 free clips against 12 used per day, so the searches
           # need subjects the first twenty-five never asked for. Same rule: nature, nobody in it.
           'rocky coast', 'green hills', 'misty lake', 'pine trees', 'ocean horizon',
           'desert sunset', 'river bank', 'clouds over mountains', 'snowy field', 'rainy window',
           # added Dec 6 (later): the forty queries above now return nothing that is not already
           # known, so discovery writes zero candidates. These ask for subjects none of them named.
           'bamboo forest', 'glacier ice', 'salt flat', 'canyon river', 'fjord',
           'hot spring steam', 'ice cave', 'snowy pine forest', 'mountain stream rocks',
           'sunrise over fog', 'winter lake', 'coastal fog',
           'tropical island', 'cave water', 'autumn leaves', 'sunset clouds', 'mountain peak',
           'deep forest', 'calm sea', 'water stream', 'grassy field', 'frozen lake',
           # added Dec 6 (third batch): the forty-five above are mined out too. These name subjects
           # none of them asked for, and every one of them is a thing with nobody in it.
           'snow falling', 'lightning storm', 'underwater', 'tide pool', 'sand ripples',
           'mountain ridge', 'birch forest', 'wildflowers', 'dew on grass', 'sea foam',
           'sun through trees', 'starry sky', 'aurora borealis', 'volcanic landscape',
           'creek stones', 'misty valley', 'river rapids', 'ocean cliffs', 'frozen river',
           'snow drift']
GOOD = ('lake', 'mountain', 'forest', 'desert', 'wave', 'river', 'stream', 'cloud', 'star', 'snow',
        'leaf', 'leaves', 'moss', 'waterfall', 'valley', 'sky', 'sunrise', 'sunset', 'fog', 'mist',
        'sea', 'beach', 'cliff', 'field', 'meadow', 'glacier', 'canyon', 'rock', 'tree', 'rain',
        'dune', 'hill', 'nature')
BAD = ('girl', 'boy', 'man', 'woman', 'people', 'person', 'photograph', 'walk', 'driv', 'hand',
       'couple', 'friend', 'crowd', 'city', 'car', 'street', 'business', 'office', 'kayak', 'ski',
       'banana', 'pavement', 'building', 'house', 'market', 'food', 'coffee', 'dog', 'cat', 'boat',
       'ship', 'plane', 'premium', 'ai-generated', 'selfie', 'hollywood', 'tourist', 'figure',
       'cafe', 'cloak', 'family', 'camper', 'van', 'dancing', 'singing', 'collecting', 'pilot',
       'close-up', 'road', 'cross', 'trunk', 'palm')


def discover():
    here = os.path.dirname(os.path.abspath(__file__))
    have = set(json.load(open(os.path.join(here, 'pool.json')))['clips'])
    found = set()
    for q in QUERIES:
        url = 'https://coverr.co/s?q=' + urllib.parse.quote(q)
        try:
            html = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}),
                                          timeout=45).read().decode('utf-8', 'replace')
        except Exception as e:
            print('skip', q, e)
            continue
        got = re.findall(r'https://cdn\.coverr\.co/videos/([A-Za-z0-9._-]+)/1080p\.mp4', html)
        print('%-16s %d urls' % (q, len(got)))
        found.update(got)
    # A clip rejected on a contact sheet is in MANUAL_DENY for good: discovery must not offer it
    # again, or every new candidate list is mostly clips already looked at and turned down.
    from backgrounds import _banned, MANUAL_DENY
    cand = sorted(s for s in found
                  if s not in have
                  and s not in MANUAL_DENY
                  and not _banned(s)
                  and not any(b in s.lower() for b in BAD)
                  and any(g in s.lower() for g in GOOD))
    out = os.path.join(here, 'pool_candidates.json')
    # Two discoverers share this queue: Coverr here, Mixkit in fetch_mixkit.py. Each writes the file,
    # so without a merge the second run erases the first one's untouched candidates. On Dec 6 a
    # Coverr run threw away 33 Mixkit candidates that had never been looked at, and they had to be
    # discovered again. Keep what is already queued and add to it.
    try:
        kept = [s for s in (json.load(open(out)).get('candidates') or [])
                if s not in have and s not in MANUAL_DENY]
    except Exception:
        kept = []
    cand = sorted(set(cand) | set(kept))
    json.dump({'found_at': __import__('datetime').date.today().isoformat(), 'candidates': cand},
              open(out, 'w'), indent=1)
    print('%d candidate(s) written to %s - vet them with vet.py before adding any'
          % (len(cand), out))
    return 0
D = os.environ.get('AYAT_DIR', '/downloads/ayat') + '/pool'
os.makedirs(D, exist_ok=True)
def get(s):
    p = f'{D}/{s}.mp4'
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        return s
    # The pool takes two sources now; the slug says which one this is.
    from backgrounds import clip_url
    req = urllib.request.Request(clip_url(s), headers={'User-Agent': 'Mozilla/5.0'})
    open(p, 'wb').write(urllib.request.urlopen(req, timeout=120).read())
    return s
if __name__ == '__main__':
    if '--discover' in sys.argv:
        raise SystemExit(discover())
    with cf.ThreadPoolExecutor(6) as ex:
        for s in ex.map(get, json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pool.json')))['clips']):
            print('ok', s)
