# The day's board: which slots have gone out, which are still missing.
#   python3 status.py [--day 2026-12-05] [--json] [--week N]
# Slots are the owner's schedule in Cairo time: six a day since Dec 8 (Main, from the owner):
# 05:00, 12:00, 16:00, 20:00, 22:00, 01:00, the long at noon and shorts in the other five. A slot whose
# time has passed today with no post in posts.jsonl exits 1, so a missed slot shows up in the hourly
# digest instead of being noticed by the owner first.
import datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import log_post
import pause

SLOTS = [('01:00', 'short'), ('05:00', 'short'), ('12:00', 'short'),
         ('16:00', 'short'), ('20:00', 'long'), ('22:00', 'short')]
# Every slot is meant to reach all five pages. The digest reads this line, so a slot that went out
# on YouTube only cannot read as complete just because the video exists somewhere.
EXPECTED = ('youtube', 'tiktok', 'x', 'threads', 'pinterest')
# Instagram is not a every-slot platform. Main routed it to the 01:10 and 05:10 shorts and to the
# Instagram, computed per slot (Dec 9 13:42, auditor Dec 11). Leaving it out of EXPECTED made a day
# read "complete" while Instagram had two of six slots, and adding it everywhere would report four
# slots missing it every day - a coverage line nobody can act on.
#
# The long never goes to Instagram (owner decision, Dec 11 01:54): Instagram refuses any video over
# 20 minutes ("Videos must be 20 minutes or less", measured on the 35:53 Al-Kahf long), and the
# owner's rule is that the video is never trimmed, compressed or split to fit a platform. The long
# airs on YouTube, X and Threads only, so Instagram is expected only for the two short slots.
IG_SHORT_SLOTS = ('01:00', '05:00')


def expected_for(kind, hhmm, surah=None):
    """The platforms this slot is supposed to carry."""
    out = list(EXPECTED)
    if kind == 'short' and hhmm in IG_SHORT_SLOTS:
        out.append('instagram')
    return tuple(out)
# A slot goes out a little early when the render and upload finish ahead of time, so a slot
# owns posts from LEAD minutes before its start until LEAD before the next slot.
LEAD = datetime.timedelta(minutes=30)
# The six-slot board took effect at 04:55 on Dec 8 (Main, from the owner). A slot whose clock time
# on that day fell before this moment was not a slot then, so the board reports it as pre-board
# instead of MISSED - a board change must not manufacture a missed slot out of yesterday's schedule.
BOARD_FROM = (2026, 12, 8, 4, 55)
# Where the surah folders live. Read from the environment so a test can point the week view at a
# scratch directory instead of the real library.
AYAT = os.environ.get('AYAT_DIR', '/downloads/ayat')



def _slot_surah(day, hhmm):
    """The chapter a slot is built from, or None when nothing on disk says.

    Read the same way day_ranges reads it: the day's plan names the folder, and that folder's
    build.json says what was really built there. A build.json that names another day describes a
    different video in a folder keyed by surah, so it is not this slot's chapter.
    """
    try:
        plan = json.load(open(os.path.join(AYAT, 'plan', '%s.json' % day.isoformat()),
                              encoding='utf-8'))
    except (OSError, ValueError):
        return None
    import prep
    hit = next(((rel, p) for slot, kind, rel, p in prep.SLOTS if slot == hhmm), None)
    if not hit:
        return None
    # The tag is what the plan and the log call the slot; the folder is the first part of the
    # slot's file path, which for the long is 'full' while its tag is 'long'.
    rel, tag = hit
    sub = rel.split('/')[0]
    folder = plan.get(tag) or plan.get(sub)
    if not folder:
        return None
    try:
        b = json.load(open(os.path.join(folder, sub, 'build.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None
    owner = b.get('day')
    if owner and owner != day.isoformat():
        return None
    return b.get('surah')


def board(date):
    """A slot owns the posts logged between it and the next slot, so two shorts cannot both claim
    the same upload, and a backfilled log line lands where it actually went."""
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
        cutoff = now.replace(year=BOARD_FROM[0], month=BOARD_FROM[1], day=BOARD_FROM[2],
                             hour=BOARD_FROM[3], minute=BOARD_FROM[4], second=0, microsecond=0)
        if start < cutoff:
            out.append({'slot': hhmm, 'kind': kind, 'posts': [], 'state': 'pre-board',
                        'coverage': [], 'paused': [], 'missing': [],
                        'want': list(expected_for(kind, hhmm))})
            continue
        if i + 1 < len(SLOTS):
            nh, nm = (int(x) for x in SLOTS[i + 1][0].split(':'))
            end = start.replace(hour=nh, minute=nm)
        else:
            # The night slot runs into the next calendar day: its window ends where the next
            # day's first slot begins, so no post is ever claimed by two slots.
            nh, nm = (int(x) for x in SLOTS[0][0].split(':'))
            end = start.replace(hour=nh, minute=nm) + datetime.timedelta(days=1)
        lead_start, lead_end = start - LEAD, end - LEAD
        # A record that names its slot belongs to that slot, whatever its timestamp says: a pause
        # written at 06:22 for the 10:00 slot otherwise lands in the 05:00 window and makes a
        # posted slot read as paused.
        named = [r for r in rows if r.get('slot') == hhmm]
        posts = [r for r in rows if r.get('kind') == kind
                 and not r.get('slot')          # a record that names a slot belongs to that slot
                 and lead_start <= datetime.datetime.fromisoformat(r['at']) < lead_end] + named
        real = [r for r in posts if r.get('status') != 'paused']
        on_yt = any(r.get('platform') == 'youtube' for r in real)
        state = 'posted' if on_yt else ('partial' if real else
                                        ('MISSED' if now >= start else 'upcoming'))
        # A pause row is a decision, not a post: counting it as coverage made a slot that
        # posted nowhere read as 1/5.
        want = expected_for(kind, hhmm, _slot_surah(date, hhmm))
        have = [p for p in want if any(r.get('platform') == p for r in real)]
        # Main, Dec 6: a platform we are deliberately not posting to is not a missing platform.
        # Read from the pause terms as well as the log: a slot nobody remembered to write a pause
        # row for still must not read as a gap, and a pause row for a slot that posted must not
        # make a complete slot look held.
        held = pause.held(kind, hhmm, start)
        paused = [p for p in want if p not in have and (
            p in held or any(r.get('platform') == p and r.get('status') == 'paused'
                             for r in posts))]
        out.append({'slot': hhmm, 'kind': kind, 'posts': posts, 'state': state,
                    'coverage': have, 'paused': paused,
                    'want': list(want),
                    'missing': [p for p in want if p not in have and p not in paused]})
    return out


def _dur(path):
    """Duration in seconds of a pack, or None. The week view reads it so a 21 MB file that is
    actually a truncated render cannot read as ready."""
    import subprocess
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return float((r.stdout or '').strip())
    except ValueError:
        return None


def week(days, today=None):
    """Readiness for the next N days, one line each: surah, prep, long pack, slot states.

    The hourly digest used to answer "is tomorrow ready" by opening each surah folder by hand, and
    a missing prep only surfaced when a build failed at 11:25. This is the same answer in one call.
    """
    import queue as surah_queue
    today = today or datetime.date.today()
    q = surah_queue.load()
    rows = []
    for i in range(days):
        date = today + datetime.timedelta(days=i)
        e = surah_queue.pick(q, date)
        row = {'date': date.isoformat(), 'weekday': date.strftime('%a'),
               'surah': e['n'] if e else None, 'name': e['name'] if e else None,
               'why': e.get('reason', '') if e else 'rotation exhausted',
               'prep': '', 'pack': '', 'pack_s': None, 'pack_mb': None,
               'slots': [s['state'] for s in board(date)]}
        if e:
            d = os.path.join(AYAT, 'surah%d' % e['n'])
            t = os.path.join(d, 't.json')
            ayahs = len(json.load(open(t, encoding='utf-8'))) if os.path.exists(t) else 0
            wavs = len([f for f in os.listdir(d) if f.endswith('.wav')]) if os.path.isdir(d) else 0
            row['prep'] = '%d/%d' % (wavs, ayahs) if ayahs else ('dir' if os.path.isdir(d) else '-')
            pack = os.path.join(d, 'full', 'upload.mp4')
            if os.path.exists(pack):
                secs = _dur(pack)
                mb = os.path.getsize(pack) / 1e6   # decimal MB, the unit the board and the digests quote
                row['pack'] = 'READY'
                row['pack_s'], row['pack_mb'] = secs, mb
            else:
                row['pack'] = 'building' if os.path.isdir(os.path.join(d, 'full')) else 'missing'
        rows.append(row)
    return rows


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
    if args.get('week'):
        n = int(args['week']) if args['week'] is not True else 7
        rows = week(n, today=date)
        if args.get('json'):
            print(json.dumps({'from': date.isoformat(), 'days': rows}, ensure_ascii=False))
        else:
            for r in rows:
                pack = r['pack']
                if r['pack_s']:
                    pack += ' %5.1fs %5.1f MB' % (r['pack_s'], r['pack_mb'])
                print('%s %-3s %-3s %-10s prep %-6s long %-24s slots %s'
                      % (r['date'], r['weekday'], r['surah'] or '-', r['name'] or '-',
                         r['prep'], pack, '/'.join(r['slots'])))
        return 0
    b = board(date)
    if args.get('json'):
        print(json.dumps({'date': date.isoformat(), 'slots': b}, ensure_ascii=False))
    else:
        print(date.isoformat())
        for s in b:
            detail = '  '.join('%s %s' % (p.get('platform'), p.get('url'))
                               for p in [r for r in s['posts'] if r.get('status') != 'paused'][:3])
            cov = '%d/%d' % (len(s['coverage']), len(s.get('want') or EXPECTED))
            if s.get('paused'):
                cov += ' (paused ' + ', '.join(s['paused']) + ')'
            if s['missing'] and s['state'] != 'upcoming':
                cov += ' (missing ' + ', '.join(s['missing']) + ')'
            print('%-6s %-6s %-9s %-22s %s' % (s['slot'], s['kind'], s['state'], cov, detail))
    return 1 if any(s['state'] == 'MISSED' for s in b) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
