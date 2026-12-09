"""Did this ayah range already go out? The check a rebuild must run before it builds.

A slot folder keeps its build.json, so a rebuild for a later day inherits the range it was first
built with. On Dec 9 that republished Ya-Sin 21-26 (already out on Dec 8) and Al-Mulk 13-16
(already out that morning); the reuse guard cannot see it, because the background was fresh and
the day guard only compares within one day. This looks at what actually shipped, in posts.jsonl,
and answers for one range.

  python3 aired.py 36 21 26   -> AIRED  2026-12-08 سورة يس 21-26 ...   (exit 1)
  python3 aired.py 36 27 32   -> clean                                  (exit 0)
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _names():
    try:
        q = json.load(open(os.path.join(HERE, 'surah_queue.json'), encoding='utf-8'))
        return {int(e['n']): e['name'] for e in q.get('rotation', [])}
    except (OSError, ValueError, KeyError):
        return {}


def aired(n, a0, a1):
    name = _names().get(int(n))
    if not name:
        raise SystemExit('surah %s is not in surah_queue.json, so its name is unknown' % n)
    hits = []
    path = os.path.join(HERE, 'posts.jsonl')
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
        if name not in title:
            continue
        for m in re.finditer(r'(\d+)\s*[-–]\s*(\d+)', title):
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo <= int(a1) and int(a0) <= hi:
                hits.append((r.get('at', '')[:10], r.get('platform', ''), title[:60], r.get('url', '')))
                break
    return hits


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit('usage: aired.py SURAH FIRST LAST')
    hits = aired(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
    if not hits:
        print('clean %s %s-%s: nothing with this range has shipped' % tuple(sys.argv[1:4]))
        sys.exit(0)
    for h in hits:
        print('AIRED', *h)
    sys.exit(1)
