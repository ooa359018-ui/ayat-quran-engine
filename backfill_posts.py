"""One-off: put the day and the ayah range on the rows that predate those fields.

log_post.py writes both now. The rows already in the log do not have them, and day_ranges.py skips
a row with no range, so the owner's no-repeat rule had almost no history to check against: it could
only see what the day's plan and the slot folders still held.

The range comes from each row's own title and from nothing else. A slot folder's build.json holds
whatever was built there most recently, so reading it for an old row would attach today's ayahs to
a post from last week. A title that does not state a range (a chapter name alone, or '3/3') keeps
the chapter number and leaves a0/a1 off rather than guessing them.

  python3 backfill_posts.py            # rewrite posts.jsonl, keeping a .bak beside it
  python3 backfill_posts.py --dry      # say what would change, write nothing
"""
import json, os, shutil, sys

import log_post as L



def _ayah_count(surah):
    """How many ayahs that chapter has, counted from the ayah files on disk. 0 when unknown."""
    import glob
    d = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'surah%d' % int(surah))
    return len(glob.glob(os.path.join(d, '[0-9][0-9][0-9].wav')))


def main(argv):
    dry = '--dry' in argv
    rows = [json.loads(l) for l in open(L.LOG, encoding='utf-8') if l.strip()]
    out, changed = [], 0
    full = partial = none = 0
    for r in rows:
        before = json.dumps(r, sort_keys=True, ensure_ascii=False)
        # Every row gets the day it happened on, annotations included. A claim or a pause row is
        # not a post, but a row with no day is invisible to anything that groups by day, and the
        # auditor counted 25 of them as a gap (Dec 11).
        r['day'] = r.get('day') or (r.get('at') or '')[:10]
        if r.get('status') in ('claim', 'paused'):
            if json.dumps(r, sort_keys=True, ensure_ascii=False) != before:
                changed += 1
            out.append(r)
            continue
        if not r.get('surah') and r.get('title'):
            s, a0, a1 = L.parse_range(r['title'])
            if s:
                r['surah'] = s
                r['range_source'] = 'title'
                if a0 is not None:
                    r['a0'], r['a1'] = a0, a1
        if r.get('surah') and r.get('a0') and r.get('a1'):
            full += 1
        elif r.get('surah'):
            # A title that names the chapter and no part is the whole chapter, and the count of
            # ayah files on disk says how long that is. A title that carries a part marker
            # ('3/3') names a part of unknown length: it stays rangeless, and day_ranges treats a
            # rangeless row as covering its whole chapter so the no-repeat rule cannot be dodged.
            import re as _re
            title = r.get('title') or ''
            n = _ayah_count(r['surah'])
            if n and not _re.search(r'\d+\s*/\s*\d+', title):
                r['a0'], r['a1'] = 1, n
                r['range_source'] = 'chapter'
                full += 1
                print('whole chapter from the title:', r.get('at', '')[:10], r.get('platform'),
                      '|', title[:40], '->', '%d:1-%d' % (r['surah'], n))
            else:
                partial += 1
                r['range_unknown'] = True
                print('chapter only, no range in the title:', r.get('at', '')[:10],
                      r.get('platform'), '|', title[:50])
        else:
            none += 1
            print('no range and no chapter:', r.get('at', '')[:10], r.get('platform'),
                  '|', (r.get('title') or '(no title)')[:50])
        if json.dumps(r, sort_keys=True, ensure_ascii=False) != before:
            changed += 1
        out.append(r)
    print('%d row(s): %d with a full range, %d chapter only, %d with nothing, %d changed'
          % (len(rows), full, partial, none, changed))
    if dry:
        print('dry run: nothing written')
        return 0
    shutil.copy2(L.LOG, L.LOG + '.bak')
    with open(L.LOG, 'w', encoding='utf-8') as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('rewritten:', L.LOG, '(backup at %s.bak)' % L.LOG)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
