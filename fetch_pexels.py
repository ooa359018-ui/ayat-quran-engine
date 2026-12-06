# Discover background candidates from Pexels, the third free footage source.
#
#   python3 fetch_pexels.py --import /tmp/pexels_links.txt
#
# Pexels answers a plain request with a Cloudflare challenge ("Just a moment..."), so discovery
# cannot scrape it the way fetch_pool.py scrapes Coverr. It runs in the browser instead: a search
# page's anchors carry /video/<descriptive-slug>-<id>/ and /download/video/<id>/, and those lines
# are saved to a file and imported here. The slug keeps the id (the download route needs it) and
# the descriptive words (the token guard and a later rejection both need them), which is why the
# candidates from this source look like pexels-<id>-<words>.
#
# The licence is the same position as the other two: free for commercial use, no attribution, no
# watermark. The rule is the look, not the vendor, so these go through exactly the same contact
# sheet, deny list and readability gate as everything else.
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAND = os.path.join(HERE, 'pool_candidates.json')
POOL = os.path.join(HERE, 'pool.json')

VIDEO = re.compile(r'/video/([a-z0-9][a-z0-9-]*?)-(\d{6,})')
DOWNLOAD = re.compile(r'/download/video/(\d{6,})')


def slug_of(line):
    """pexels-<id>-<words> from either kind of link the search page carries, else None."""
    line = line.strip()
    if not line:
        return None
    m = VIDEO.search(line)
    if m:
        words, vid = m.group(1), m.group(2)
    else:
        m = DOWNLOAD.search(line)
        if not m:
            return None
        words, vid = 'video', m.group(1)
    words = re.sub(r'[^a-z0-9]+', '-', words.lower()).strip('-')[:60]
    return 'pexels-%s-%s' % (vid, words or 'video')


def main(argv):
    if '--import' not in argv:
        print(__doc__.strip().splitlines()[2].strip())
        return 2
    src = argv[argv.index('--import') + 1]
    from backgrounds import _banned, MANUAL_DENY
    from fetch_pool import GOOD, BAD
    pool = set(json.load(open(POOL, encoding='utf-8'))['clips'])
    try:
        queued = list(json.load(open(CAND, encoding='utf-8')).get('candidates') or [])
    except Exception:
        queued = []
    have = pool | set(queued)
    added, seen = [], set()
    for line in open(src, encoding='utf-8'):
        s = slug_of(line)
        if not s or s in have or s in seen:
            continue
        seen.add(s)
        low = s.lower()
        if s in MANUAL_DENY or _banned(s):
            continue
        if any(b in low for b in BAD) or not any(g in low for g in GOOD):
            continue
        added.append(s)
    cand = sorted(set(added) | set(queued))
    json.dump({'found_at': __import__('datetime').date.today().isoformat(), 'candidates': cand},
              open(CAND, 'w', encoding='utf-8'), indent=1)
    print('%d new candidate(s) from %s; %d queued - vet them with vet.py'
          % (len(added), os.path.basename(src), len(cand)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
