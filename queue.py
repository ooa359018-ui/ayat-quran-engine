# Which surah goes out at noon, decided in code instead of by hand at 6pm.
#   python3 queue.py next [--date 2026-12-06] [--json]   # what to build tonight
#   python3 queue.py mark 36 --date 2026-12-06           # record it as used
#   python3 queue.py list
# Friday is always Al-Kahf (18), the sunnah of reading it that day, whatever the rotation says.
# Otherwise it is the first surah in the rotation that has not gone out yet, so the long videos
# never repeat and the prep step never has to choose.
#
# "Has not gone out yet" is read from posts.jsonl, not only from a manual `mark`. On Dec 5 the
# queue believed only Al-Kahf had ever shipped while the noon long had gone out as Al-Jathiyah,
# because `mark` is a step a busy evening skips; a queue that trusts it can propose a repeat.
import datetime, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
Q = os.path.join(HERE, 'surah_queue.json')
KAHF = {'n': 18, 'name': 'الكهف'}


def load():
    return json.load(open(Q, encoding='utf-8'))


def save(d):
    json.dump(d, open(Q, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(Q, 'a', encoding='utf-8').write('\n')


def day(s=None):
    return datetime.date.fromisoformat(s) if s else datetime.date.today()


# Arabic orthography, twice now, has made a comparison quietly miss. A posted title is written the
# way a reader wants to see it - "الرَّحۡمَٰن", with harakat, a sukun and a superscript alef - while the
# rotation stores the plain name, "الرحمن". Comparing the two literally says they are different
# surahs, so a long that had just shipped looked unused and the queue proposed it again for the next
# day. The first time this class bit us it was a different comparison and the same cause. Strip the
# marks before any name is compared, and compare names through this function only.
_AR_MARKS = dict.fromkeys(
    list(range(0x0610, 0x061B)) + list(range(0x064B, 0x0660)) + [0x0670] +
    list(range(0x06D6, 0x06EE)) + [0x0640])


def norm_name(s):
    """A surah name with its diacritics, tatweel and Quranic annotation marks removed."""
    return (s or '').translate(_AR_MARKS)


def long_posts():
    """Every long post in the log as (date, surah name as written in the title)."""
    import log_post
    out = []
    for r in log_post.rows():
        if r.get('kind') != 'long':
            continue
        m = re.search(r'سورة\s+(\S+)', r.get('title') or '')
        if m:
            out.append(((r.get('at') or '')[:10], m.group(1)))
    return out


def shipped_on(date):
    """Surah names the log shows going out as a long on that date, in log order."""
    seen = []
    for at, name in long_posts():
        if at == date.isoformat() and name not in seen:
            seen.append(name)
    return seen


def shipped_before(date):
    """Surah names that already went out as a long before that date."""
    return {name for at, name in long_posts() if at and at < date.isoformat()}


def last_long_date():
    dates = [at for at, _ in long_posts() if at]
    return max(dates) if dates else None


def pick(d, date):
    """The surah for that date.

    The rotation is consumed one surah per day, so the answer for a future date is not the first
    unused surah: asking about Dec 7 on Dec 5 must not answer with Dec 6's surah, or the evening
    prep checks yesterday's folder and reads READY. Days between the last long the log shows and
    the asked date each take one surah, and a Friday takes Al-Kahf without consuming the rotation.
    """
    if date.weekday() == 4:                      # Friday
        return dict(KAHF, reason='Friday')
    used = {u['n'] for u in d.get('used', []) if u.get('n') != 18}
    before = shipped_before(date)
    last = last_long_date()
    k = 1
    if last:
        start = datetime.date.fromisoformat(last)
        k = sum(1 for i in range((date - start).days)
                if (start + datetime.timedelta(days=i + 1)).weekday() != 4)
        k = max(1, k)
    before_n = {norm_name(x) for x in before}
    fresh = [e for e in d['rotation']
             if e['n'] not in used and norm_name(e['name']) not in before_n]
    if not fresh:
        return None                               # rotation exhausted: add surahs, do not repeat
    if k > len(fresh):
        return None
    e = fresh[k - 1]
    reason = 'next in rotation' if k == 1 else '%d in line from the last long (%s)' % (k, last)
    return dict(e, reason=reason)


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 2
    cmd = argv[1]
    args, i = {}, 2
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv):
            args[a[2:]] = argv[i + 1]; i += 2
        elif a.startswith('--'):
            args[a[2:]] = True; i += 1
        else:
            args.setdefault('pos', []).append(a); i += 1
    d = load()
    if cmd == 'next':
        date = day(args.get('date'))
        # A date whose long already went out is answered with what actually went out, not with
        # the next unused surah: the prep step asks about tomorrow, but a look back at today
        # must not read as if today still had a surah to choose.
        went = shipped_on(date)
        if went and not args.get('ignore_log'):
            if args.get('json'):
                print(json.dumps({'date': date.isoformat(), 'shipped': went,
                                  'reason': 'already shipped that day'}, ensure_ascii=False))
            else:
                print('%s  %s  already shipped that day' % (date.isoformat(), '، '.join(went)))
            return 0
        e = pick(d, date)
        if not e:
            print('rotation exhausted: add surahs to surah_queue.json'); return 1
        if args.get('json'):
            print(json.dumps(dict(e, date=date.isoformat()), ensure_ascii=False))
        else:
            print('%s (%d)  %s  %s' % (e['name'], e['n'], date.isoformat(), e['reason']))
        return 0
    if cmd == 'mark':
        pos = args.get('pos') or []
        if not pos:
            print('mark needs a surah number'); return 2
        n = int(pos[0])
        date = day(args.get('date'))
        # Idempotent: a re-run must not stack a second entry for the same surah and date.
        if any(u.get('n') == n and u.get('date') == date.isoformat() for u in d.get('used', [])):
            print('already marked: surah %d on %s' % (n, date.isoformat()))
            return 0
        # A future date cannot be marked. pick() counts the long days between the last long the
        # post log shows and the asked date, so marking tomorrow as used both advances that count
        # and removes the surah from the fresh list: on Dec 5 that turned the next long from 56
        # into 78. mark records what shipped, not what is planned.
        if date > datetime.date.today() and not args.get('force'):
            print('refusing to mark %s: it is in the future, and pick() would skip a surah '
                  '(pass --force to override)' % date.isoformat())
            return 2
        d.setdefault('used', []).append({'n': n, 'date': date.isoformat(),
                                         **({'note': args['note']} if args.get('note') else {})})
        save(d)
        print('marked: surah %d on %s' % (n, date.isoformat()))
        print('marked', n, date.isoformat())
        return 0
    if cmd == 'list':
        used = {u['n']: u['date'] for u in d.get('used', [])}
        logged = {}
        for at, name in long_posts():
            logged.setdefault(name, at)
        for e in d['rotation']:
            print('%-3d %-10s marked %-10s log %s' % (e['n'], e['name'],
                                                       used.get(e['n'], '-'),
                                                       logged.get(e['name'], '-')))
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))

# Two days ahead for any long over twenty minutes (Main, Dec 5: "becomes the rule, not the
# exception"). A 30-minute surah costs about 1.6 minutes of wall clock per finished minute and
# cannot fit one evening's passes, so the day it must START is a different day from the day it
# ships, and nothing used to say so until the board was already short.
LONG_LEAD_MIN = 20.0
QURAN_TIMINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ayat',
                             'Abdul_Basit_Murattal_64kbps.json')


def est_long_seconds(n):
    """Estimated full-surah length, from the recitation's own word timings.

    Each ayah entry carries word segments in milliseconds, so the last segment's end is that
    ayah's length. Summed over a surah this is the same audio the build renders, not a guess from
    ayah count: Al-Mulk comes out near its real 453 s.
    """
    try:
        with open(QURAN_TIMINGS, encoding='utf-8') as fh:
            data = json.load(fh)
    except Exception:
        return None
    total = 0.0
    for a in data:
        if a.get('surah') != n:
            continue
        segs = a.get('segments') or []
        if segs:
            total += max(seg[-1] for seg in segs) / 1000.0
    return total or None


def lead_days(n):
    """Days of build lead a surah needs: two over twenty minutes, one otherwise."""
    est = est_long_seconds(n)
    if not est:
        return 1
    return 2 if est / 60.0 > LONG_LEAD_MIN else 1
