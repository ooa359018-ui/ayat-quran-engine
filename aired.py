"""Did this ayah range already go out? The check a rebuild must run before it builds.

A slot folder keeps its build.json, so a rebuild for a later day inherits the range it was first
built with. On Dec 9 that republished Ya-Sin 21-26 (already out on Dec 8) and Al-Mulk 13-16
(already out that morning); the reuse guard cannot see it, because the background was fresh and
the day guard only compares within one day. This looks at what actually shipped, in posts.jsonl,
and answers for one range.

  python3 aired.py 36 21 26   -> AIRED  2026-12-08 سورة يس 21-26 ...   (exit 1)
  python3 aired.py 36 27 32   -> clean                                  (exit 0)
"""
import json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))


def _names():
    try:
        q = json.load(open(os.path.join(HERE, 'surah_queue.json'), encoding='utf-8'))
        return {int(e['n']): e['name'] for e in q.get('rotation', [])}
    except (OSError, ValueError, KeyError):
        return {}


# Arabic titles are written with and without harakat, and the same surah name appears in both
# forms in posts.jsonl. On Dec 8 a short went out titled "سورة الوَاقِعَةِ 1-5"; on Dec 10 the
# rebuild asked about "الواقعة" and the plain substring test missed it, so a range that had
# already shipped was built and published again (Q6svMGZnYXI and noCurU7zzIw are the same 56:1-5).
# The comparison now strips what only changes how the same word is written, never which word it is.
_TASHKEEL = dict.fromkeys(
    list(range(0x064B, 0x0653)) + [0x0670, 0x0653, 0x0654, 0x0655, 0x0640]
    + list(range(0x06D6, 0x06EE)) + list(range(0x0610, 0x061B)))
_ALEF = {0x0622: 0x0627, 0x0623: 0x0627, 0x0625: 0x0627, 0x0671: 0x0627,
         0x0649: 0x064A, 0x0629: 0x0647}


def _norm(text):
    """Fold a title to the letters that carry meaning: no harakat, no tatweel, one alef, one ya."""
    if not text:
        return ''
    t = unicodedata.normalize('NFKC', str(text))
    t = t.translate(_TASHKEEL).translate(_ALEF)
    return re.sub(r'\s+', ' ', t).strip()


def aired(n, a0, a1, path=None):
    name = _names().get(int(n))
    if not name:
        raise SystemExit('surah %s is not in surah_queue.json, so its name is unknown' % n)
    hits = []
    path = path or os.path.join(HERE, 'posts.jsonl')
    if not os.path.exists(path):
        return hits
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        title = r.get('title') or ''
        # A bounded match, not a substring: the rotation includes single-letter names (ق, ص) and
        # "ص" sits inside "القصص", so a plain `in` marked Qaf and Sad as aired off other surahs'
        # titles. The name has to stand as its own word, the way a title writes "سورة <name>".
        nt = _norm(title)
        m = re.search(r'(?<!\S)' + re.escape(_norm(name)) + r'(?!\S)', nt)
        if not m:
            continue
        # The range that belongs to this surah: the first number pair after the name, before the
        # next separator. Reading the first pair in the whole title made any other number pair -
        # a part number, a duration written with a dash - look like ayahs.
        tail = re.split(r'[|｜,،]', nt[m.end():m.end() + 60])[0]
        mr = re.search(r'(?:\d{1,3}\s*:\s*)?(\d{1,3})\s*[-–]\s*(\d{1,3})', tail)
        if not mr:
            continue
        lo, hi = int(mr.group(1)), int(mr.group(2))
        if lo <= int(a1) and int(a0) <= hi:
            hits.append((r.get('at', '')[:10], r.get('platform', ''), title[:60], r.get('url', '')))
    return hits


REGRESSION = [  # (surah, first, last, must_find) - the pair that the guard missed on Dec 10
    (56, 1, 5, True),   # Q6svMGZnYXI (Dec 8, titled with harakat) and noCurU7zzIw (Dec 10)
    (56, 12, 17, None),  # a range this log has never shipped: must stay clean
]

# The selftest reads a log it writes itself. Pointing it at the real posts.jsonl made the "clean"
# case rot: 6-11 went out on Dec 10, then 12-17 at 16:00, and each time the check that proves the
# guard is not blind turned into a failure that said nothing about the guard.
SELFTEST_LOG = [
    {'at': '2026-12-08T09:00:00+02:00', 'platform': 'youtube',
     'title': 'سورة الوَاقِعَةِ 1-5', 'url': 'https://example.invalid/a'},
    {'at': '2026-12-10T12:00:00+02:00', 'platform': 'youtube',
     'title': 'سورة الواقعة 6-11 | تلاوة خاشعة', 'url': 'https://example.invalid/b'},
]


def selftest():
    import tempfile
    bad = 0
    d = tempfile.mkdtemp()
    path = os.path.join(d, 'posts.jsonl')
    with open(path, 'w', encoding='utf-8') as fh:
        for row in SELFTEST_LOG:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    for n, a0, a1, must in REGRESSION:
        hits = aired(n, a0, a1, path=path)
        found = bool(hits)
        if must is None:
            ok = not found
        else:
            ok = found == must
        print(('PASS' if ok else 'FAIL'), '%s:%s-%s' % (n, a0, a1),
              'aired' if found else 'clean', len(hits), 'row(s)')
        for h in hits[:3]:
            print('   ', *h[:3], h[3])
        if not ok:
            bad += 1
    return 1 if bad else 0


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == '--selftest':
        sys.exit(selftest())
    if len(sys.argv) != 4:
        raise SystemExit('usage: aired.py SURAH FIRST LAST')
    hits = aired(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
    if not hits:
        print('clean %s %s-%s: nothing with this range has shipped' % tuple(sys.argv[1:4]))
        sys.exit(0)
    for h in hits:
        print('AIRED', *h)
    sys.exit(1)
