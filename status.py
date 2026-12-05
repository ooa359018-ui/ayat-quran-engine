# The day's board: which slots have gone out, which are still missing.
#   python3 status.py [--day 2026-12-05] [--json]
# Slots are the owner's schedule in Cairo time (short 5:00, short 10:00, long 12:00). A slot whose
# time has passed today with no post in posts.jsonl exits 1, so a missed slot shows up in the hourly
# digest instead of being noticed by the owner first.
import datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import log_post

SLOTS = [('05:00', 'short'), ('10:00', 'short'), ('12:00', 'long')]
# Every slot is meant to reach all five pages. The digest reads this line, so a slot that went out
# on YouTube only cannot read as complete just because the video exists somewhere.
EXPECTED = ('youtube', 'tiktok', 'x', 'threads', 'pinterest')
# A slot goes out a little early when the render and upload finish ahead of time, so a slot
# owns posts from LEAD minutes before its start until LEAD before the next slot.
LEAD = datetime.timedelta(minutes=30)


def board(date):
    """A slot owns the posts logged between it and the next slot, so the 5am and 10am shorts
    cannot both claim the same upload, and a backfilled log line lands where it actually went."""
    rows = [r for r in log_post.rows() if r.get('at', '').startswith(date.isoformat())]
    now = datetime.datetime.now().astimezone()
    out = []
    for i, (hhmm, kind) in enumerate(SLOTS):
        h, m = (int(x) for x in hhmm.split(':'))
        # The slot's clock time belongs to the date being asked about, not to today. Reading
        # tomorrow's board with today's date made every future slot read MISSED, which is exactly
        # the line a prep run would have reported, and a wrong one.
        start = now.replace(year=date.year, month=date.month, day=date.day,
                            hour=h, minute=m, second=0, microsecond=0)
        if i + 1 < len(SLOTS):
            nh, nm = (int(x) for x in SLOTS[i + 1][0].split(':'))
            end = start.replace(hour=nh, minute=nm)
        else:
            end = start + datetime.timedelta(hours=12)
        lead_start, lead_end = start - LEAD, end - LEAD
        posts = [r for r in rows if r.get('kind') == kind
                 and lead_start <= datetime.datetime.fromisoformat(r['at']) < lead_end]
        on_yt = any(r.get('platform') == 'youtube' for r in posts)
        state = 'posted' if on_yt else ('partial' if posts else
                                        ('MISSED' if now >= start else 'upcoming'))
        have = [p for p in EXPECTED if any(r.get('platform') == p for r in posts)]
        out.append({'slot': hhmm, 'kind': kind, 'posts': posts, 'state': state,
                    'coverage': have, 'missing': [p for p in EXPECTED if p not in have]})
    return out


def main(argv):
    args, i = {}, 1
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv) and not argv[i + 1].startswith('--'):
            args[a[2:]] = argv[i + 1]; i += 2
        elif a.startswith('--'):
            args[a[2:]] = True; i += 1
        else:
            i += 1
    date = datetime.date.fromisoformat(args['day']) if args.get('day') else datetime.date.today()
    b = board(date)
    if args.get('json'):
        print(json.dumps({'date': date.isoformat(), 'slots': b}, ensure_ascii=False))
    else:
        print(date.isoformat())
        for s in b:
            detail = '  '.join('%s %s' % (p.get('platform'), p.get('url')) for p in s['posts'][:3])
            cov = '%d/%d' % (len(s['coverage']), len(EXPECTED))
            if s['missing'] and s['state'] != 'upcoming':
                cov += ' (missing ' + ', '.join(s['missing']) + ')'
            print('%-6s %-6s %-9s %-22s %s' % (s['slot'], s['kind'], s['state'], cov, detail))
    return 1 if any(s['state'] == 'MISSED' for s in b) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
