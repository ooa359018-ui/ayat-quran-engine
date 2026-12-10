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


def main(argv):
    dry = '--dry' in argv
    rows = [json.loads(l) for l in open(L.LOG, encoding='utf-8') if l.strip()]
    out, changed = [], 0
    full = partial = none = 0
    for r in rows:
        if r.get('status') in ('claim', 'paused'):
            out.append(r)
            continue
        before = json.dumps(r, sort_keys=True, ensure_ascii=False)
        r['day'] = r.get('day') or (r.get('at') or '')[:10]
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
            partial += 1
            print('chapter only, no range in the title:', r.get('at', '')[:10],
                  r.get('platform'), '|', (r.get('title') or '')[:50])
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
