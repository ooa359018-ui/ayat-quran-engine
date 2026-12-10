# The facts the hourly digest quotes, printed from files instead of remembered.
#
#   python3 digest_facts.py [--day 2026-12-06] [--hours 24]
#
# Three things went wrong in digests that a script cannot get wrong: a view number attached to
# the wrong upload of the same clip, a loudness line quoted twice because the log records the
# same measurement twice, and a slot reported as fine that `slot.py status` calls NO RUN. This
# prints the post list with each row's orientation, names a clip's two uploads together, keeps
# one loudness measurement per file, and ends with the slot board verbatim.
#
# It prints only what is on disk. Views and comments come from the browser and are the reader's
# to attach to the URL printed here, never to a title they recognise.
#
# The CODE section exists because shipped commits kept going unreported: they were in the repo and
# in nobody's message. It reads origin/main (what is actually published) and names any local commit
# that has not been pushed, so a digest cannot silently skip a change or credit one that is not up.
import json, os, re, subprocess, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
POSTS = os.path.join(HERE, 'posts.jsonl')
LOUD = os.path.join(HERE, 'loudness_log.jsonl')
REPLIES = os.path.join(HERE, 'replies.jsonl')
LAND = ' (landscape)'


def rows(path):
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def dims(path):
    try:
        out = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                       '-show_entries', 'stream=width,height', '-of', 'csv=p=0', path],
                                      text=True, stderr=subprocess.DEVNULL)
        w, h = [int(x) for x in out.strip().split(',')[:2]]
        return w, h
    except Exception:
        return None


def orientation(row):
    """vertical or landscape, from the file when it is still here, else from the title.

    The title is the weaker source: a landscape copy logged without the marker reads as
    vertical, which is how a digest once put a copy's number on the real Short.
    """
    d = dims(row.get('file') or '')
    if d:
        return 'vertical' if d[1] > d[0] else 'landscape'
    return 'landscape' if LAND.strip() in (row.get('title') or '') else 'vertical'


def clip_key(row):
    """The same clip uploaded twice shares this key: same platform, kind and title, minus the
    landscape marker that only exists to tell the copies apart."""
    return (row.get('platform'), row.get('kind'),
            (row.get('title') or '').replace(LAND, '').strip())


NOT_A_POST = ('paused', 'failed', 'skipped', 'refused', 'blocked')


def studio_id(url):
    """The video id in a YouTube URL. Views are read from that video's own analytics page, because
    the content table lists two uploads with the same title and the same length and their columns
    differ by orders of magnitude. That is how a digest once put a Short's neighbour's number on it."""
    m = re.search(r'(?:shorts/|youtu\.be/|[?&]v=)([A-Za-z0-9_-]{11})', url or '')
    return m.group(1) if m else None


def is_post(row):
    """A row in the log is a post only when it carries a URL.

    The log also carries markers for what was deliberately not posted: a paused platform, a slot
    that refused to run. On Dec 6 those two TikTok pause markers printed as uploads at 06:22 that
    never happened, which is exactly the kind of line a digest must not carry.
    """
    if (row.get('status') or '') in NOT_A_POST:
        return False
    return bool((row.get('url') or '').strip())


def latest_loudness(path=None):
    """One row per file: the last measurement wins, because the log records a re-measure."""
    best = {}
    for r in rows(path or LOUD):
        f = r.get('file')
        if f:
            best[f] = r
    return best


def commits(hours):
    """Commits on origin/main inside the window, newest first, plus the count of unpushed local work.

    origin/main is refreshed first. A push that goes to the URL directly (the deploy-key route this
    box uses, because the configured remote cannot be changed) does not move the remote-tracking
    ref, so without the fetch the digest kept reporting work as unpushed after it had shipped.
    """
    try:
        subprocess.run(['git', 'fetch', '-q', 'origin'], cwd=HERE, timeout=25,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    try:
        out = subprocess.check_output(['git', 'log', 'origin/main', '--since=%d hours ago' % int(hours),
                                       '--pretty=%h\t%ad\t%s', '--date=format:%H:%M'],
                                      cwd=HERE, text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return None, None
    rows_ = []
    for line in out.strip().splitlines():
        parts = line.split('\t', 2)
        if len(parts) == 3:
            rows_.append(tuple(parts))
    try:
        ahead = int(subprocess.check_output(['git', 'rev-list', '--count', 'origin/main..HEAD'],
                                            cwd=HERE, text=True,
                                            stderr=subprocess.DEVNULL).strip() or 0)
    except Exception:
        ahead = None
    return rows_, ahead


def print_code(hours):
    rows_, ahead = commits(hours)
    print('CODE (commits on origin/main in the last %g h)' % hours)
    if rows_ is None:
        print('  could not read the git log here - say so rather than reporting no commits')
        return
    if not rows_:
        print('  none')
    for h, t, subj in rows_:
        print('  %s  %s  %s' % (t, h, subj))
    if ahead:
        print('  %d local commit(s) NOT pushed yet: they are not shipped and must not be reported as shipped' % ahead)


def since(stamp, hours):
    try:
        t = datetime.datetime.fromisoformat(stamp)
    except Exception:
        return False
    if t.tzinfo is None:
        t = t.astimezone()
    return t >= datetime.datetime.now().astimezone() - datetime.timedelta(hours=hours)


def print_replies(hours):
    """What was actually answered, from replies.jsonl and nothing else.

    Auditor, Dec 11: the digest reported comment replies while nothing on disk recorded one, so the
    claim could only be taken on trust. A reply is claimed here only when log_reply.py wrote it
    down; with no row the line says so, which is also the honest answer for a quiet hour.
    """
    now = datetime.datetime.now().astimezone()
    since = now - datetime.timedelta(hours=hours)
    got = []
    for r in rows(REPLIES):
        try:
            at = datetime.datetime.fromisoformat(r.get('at') or '')
        except ValueError:
            continue
        if at >= since:
            got.append(r)
    if not got:
        print('REPLIES 0 logged in the last %d h - no reply may be claimed' % hours)
        return
    print('REPLIES %d logged in the last %d h' % (len(got), hours))
    for r in got:
        print('  %s  %-9s %-18s %s' % (r.get('at', '')[11:16], r.get('platform', '?'),
                                       (r.get('to') or '-')[:18], (r.get('reply') or '')[:70]))


def main(argv):
    day, hours = None, 24.0
    i = 1
    while i < len(argv):
        if argv[i] == '--day' and i + 1 < len(argv):
            day = argv[i + 1]; i += 2; continue
        if argv[i] == '--hours' and i + 1 < len(argv):
            try:
                hours = float(argv[i + 1])
            except ValueError:
                pass
            i += 2; continue
        i += 1
    sel_all = [r for r in rows(POSTS)
               if (r.get('at', '').startswith(day) if day else since(r.get('at', ''), hours))]
    sel_all.sort(key=lambda r: r.get('at', ''))
    sel = [r for r in sel_all if is_post(r)]
    held = [r for r in sel_all if not is_post(r)]
    print('POSTS %s (%d)' % (('on ' + day) if day else ('in the last %g h' % hours), len(sel)))
    groups = {}
    for r in sel:
        groups.setdefault(clip_key(r), []).append(r)
    for r in sel:
        print('  %s  %-9s %-5s %-9s %s' % (r.get('at', '')[11:16], r.get('platform', '?'),
                                           r.get('kind', ''), orientation(r), r.get('url', '')))
        if r.get('title'):
            print('        %s' % r['title'])
        if r.get('platform') == 'youtube':
            vid = studio_id(r.get('url'))
            if vid:
                print('        views: https://studio.youtube.com/video/%s/analytics/tab-overview/period-default'
                      ' (the number after the Views label, not the table column)' % vid)
    for key, rs in groups.items():
        urls = [r.get('url') for r in rs]
        if len(set(urls)) > 1:
            print('  TWO UPLOADS of %s %s - report BOTH numbers, never the higher one:' %
                  (key[0], key[1]))
            for r in rs:
                print('        %-9s %s' % (orientation(r), r.get('url')))
    if held:
        # Say what was deliberately not posted instead of dropping it: a silent gap reads as a
        # slot nobody ran, which is a different and worse thing than a slot held on purpose.
        print('NOT POSTED (%d) - markers in the log, not uploads' % len(held))
        for r in held:
            print('  %s  %-9s %-5s %-8s %s' % (r.get('at', '')[11:16], r.get('platform', '?'),
                                               r.get('kind', ''), r.get('status', ''),
                                               r.get('slot') or r.get('url', '')))
            why = (r.get('reason') or '').strip()
            if why:
                print('        %s' % (why if len(why) <= 150 else why[:150] + '...'))
    loud = latest_loudness()
    if sel:
        print('LOUDNESS (one measurement per file)')
        seen = set()
        for r in sel:
            f = r.get('file')
            if not f or f in seen or f not in loud:
                continue
            seen.add(f)
            m = loud[f]
            print('  %-9s %6.1f s  %6.1f LUFS  peak %5.1f  %s' %
                  (orientation(r), m.get('dur') or 0, m.get('lufs') or 0, m.get('true_peak') or 0,
                   os.path.basename(f)))
    print_replies(hours)
    print_code(hours)
    d = day or datetime.date.today().isoformat()
    print('SLOTS %s' % d)
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, 'slot.py'), 'status', '--day', d],
                             capture_output=True, text=True, timeout=60, cwd=HERE)
        for line in (out.stdout or '').strip().splitlines():
            print('  ' + line)
        if out.returncode:
            print('  slot.py status exited %d: %s' % (out.returncode, (out.stderr or '')[:200]))
    except Exception as e:
        print('  slot.py status could not run: %s' % e)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
