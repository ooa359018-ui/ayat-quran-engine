"""One row per read, per video, per platform, timestamped.

Named numbers_log, not numbers: a module called numbers.py shadows the standard library one that
numpy and the frame tests import, and on Dec 10 that broke five checks the moment it landed.

Main, Dec 10: "start storing a numbers history. One row per read, per video, per platform,
timestamped." The digest could quote a number only while somebody remembered the last one, so
"views moved" was a memory, not a comparison, and a value that failed to load had to be described
in prose because there was nowhere to put "not checked".

Two rules the file keeps:
  * A number that was not read is never written as 0. Pass it in --unread, or leave it out. The
    digest can then say "not checked" from the record instead of from somebody's honesty.
  * Nothing is ever rewritten. Every read appends, so a trend is the file's own order.

  python3 numbers_log.py add --platform youtube --video iL51XzOEgdM --slot 22:00 \
                         --title 'سورة الواقعة 18-23' --views 0 --comments 0
  python3 numbers_log.py add --platform youtube --scope channel --views-7d 17500 --watch-hours 92.5 \
                         --subscribers 106 --subscribers-gained 90 --unread '48h views'
  python3 numbers_log.py add --platform instagram --video DgyAKRyhRTO --likes 59 --unread comments
  python3 numbers_log.py list [--platform youtube] [--video ID] [--days 2]
  python3 numbers_log.py trend --platform youtube --video iL51XzOEgdM
"""
import datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.environ.get('AYAT_NUMBERS_LOG') or os.path.join(HERE, 'numbers_log.jsonl')
NUMERIC = ('views', 'likes', 'comments', 'followers', 'shares', 'watch_hours', 'views_7d',
           'views_48h', 'subscribers', 'subscribers_gained')
PLATFORMS = ('youtube', 'tiktok', 'x', 'threads', 'instagram', 'pinterest')


def rows():
    if not os.path.exists(LOG):
        return []
    out = []
    for line in open(LOG, encoding='utf-8'):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def _at(value):
    now = datetime.datetime.now().astimezone()
    if not value:
        return now.isoformat(timespec='seconds')
    if len(value) == 5 and value[2] == ':':
        h, m = (int(x) for x in value.split(':'))
        return now.replace(hour=h, minute=m, second=0, microsecond=0).isoformat(timespec='seconds')
    return datetime.datetime.fromisoformat(value).astimezone().isoformat(timespec='seconds')


def _num(v):
    """A read number, or None. '1,234' and '1.2K' are what a page shows, not what a log stores."""
    if v is None:
        return None
    s = str(v).strip().replace(',', '')
    if not s:
        return None
    try:
        if s[-1] in 'Kk':
            return int(round(float(s[:-1]) * 1000))
        if s[-1] in 'Mm':
            return int(round(float(s[:-1]) * 1000000))
        f = float(s)
        return int(f) if f == int(f) else f
    except ValueError:
        return None


def add(args):
    rec = {'at': _at(args.get('at'))}
    plat = args.get('platform')
    if plat not in PLATFORMS:
        print('unknown platform %r - choose from %s' % (plat, ', '.join(PLATFORMS)))
        return 2
    rec['platform'] = plat
    rec['scope'] = args.get('scope') or ('video' if args.get('video') else 'channel')
    for k in ('video', 'title', 'slot', 'note', 'url'):
        if args.get(k):
            rec[k] = args[k]
    got = 0
    for k in NUMERIC:
        v = _num(args.get(k))
        if v is not None:
            rec[k] = v
            got += 1
    unread = [u.strip() for u in str(args.get('unread') or '').replace('_', ' ').split(',')
              if u.strip()]
    if unread:
        rec['unread'] = unread
    if not got and not unread:
        print('refusing a numbers row with no number and nothing marked unread: an empty row says '
              'nothing about what was or was not read')
        return 2
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


def _sel(args):
    out = rows()
    if args.get('platform'):
        out = [r for r in out if r.get('platform') == args['platform']]
    if args.get('video'):
        out = [r for r in out if r.get('video') == args['video']]
    if args.get('scope'):
        out = [r for r in out if r.get('scope', '') == args['scope']]
    if args.get('days'):
        cutoff = (datetime.datetime.now().astimezone()
                  - datetime.timedelta(days=float(args['days']))).isoformat()
        out = [r for r in out if r.get('at', '') >= cutoff]
    return out


def show(args):
    sel = _sel(args)
    for r in sel:
        head = '%s  %-9s %-7s %s' % (r['at'][:16], r['platform'], r.get('scope', ''),
                                     r.get('video') or r.get('slot') or '')
        nums = ' '.join('%s=%s' % (k, r[k]) for k in NUMERIC if k in r)
        extra = ('  unread: ' + ', '.join(r['unread'])) if r.get('unread') else ''
        print('%s  %s%s' % (head, nums, extra))
    print('%d row(s)' % len(sel))
    return 0


def trend(args):
    """The series for one video, oldest first, with the change from the first read."""
    sel = _sel(args)
    if not sel:
        print('no rows for that selection')
        return 1
    keys = [k for k in NUMERIC if any(k in r for r in sel)]
    for k in keys:
        vals = [(r['at'][:16], r[k]) for r in sel if k in r]
        if not vals:
            continue
        first, last = vals[0][1], vals[-1][1]
        print('%-18s %s  (%s -> %s)' % (k, '  '.join('%s@%s' % (v, t) for t, v in vals),
                                        first, last))
    unread = sorted({u for r in sel for u in (r.get('unread') or [])})
    if unread:
        print('never read in this window: %s' % ', '.join(unread))
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, args, i = argv[1], {}, 2
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv):
            # Flags are typed with dashes (--views-7d) and the fields are named with underscores;
            # without this the flag was accepted and then silently stored nowhere.
            args[a[2:].replace('-', '_')] = argv[i + 1]
            i += 2
        else:
            i += 1
    if cmd == 'add':
        return add(args)
    if cmd == 'list':
        return show(args)
    if cmd == 'trend':
        return trend(args)
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
