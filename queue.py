# Which surah goes out at noon, decided in code instead of by hand at 6pm.
#   python3 queue.py next [--date 2026-12-06] [--json]   # what to build tonight
#   python3 queue.py mark 36 --date 2026-12-06           # record it as used
#   python3 queue.py list
# Friday is always Al-Kahf (18), the sunnah of reading it that day, whatever the rotation says.
# Otherwise it is the first surah in the rotation that has not gone out yet, so the long videos
# never repeat and the prep step never has to choose.
import datetime, json, os, sys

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


def pick(d, date):
    if date.weekday() == 4:                      # Friday
        return dict(KAHF, reason='Friday')
    used = {u['n'] for u in d.get('used', []) if u.get('n') != 18}
    for e in d['rotation']:
        if e['n'] not in used:
            return dict(e, reason='next in rotation')
    return None                                   # rotation exhausted: add surahs, do not repeat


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
        d.setdefault('used', []).append({'n': n, 'date': date.isoformat(),
                                         **({'note': args['note']} if args.get('note') else {})})
        save(d)
        print('marked', n, date.isoformat())
        return 0
    if cmd == 'list':
        used = {u['n']: u['date'] for u in d.get('used', [])}
        for e in d['rotation']:
            print('%-3d %-10s %s' % (e['n'], e['name'], used.get(e['n'], '-')))
        return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
