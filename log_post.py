# Every post the engine makes, in one append-only log, so nothing is posted twice and the hourly
# digest can read what actually went out instead of trusting memory.
#
#   python3 log_post.py add --platform youtube --url https://youtu.be/XXXX --file /downloads/ayat/surah55/v1/short_v1.mp4 \
#                           --title 'سورة الرحمن 55:1-4' [--kind short|long|image] [--slot 05:00] [--note 'backfilled'] \
#                           [--caption-file /tmp/cap.txt | --caption 'TEXT'] \
#                           [--at 09:36 | --at 2026-12-05T09:36:00+02:00]   # when it actually went out
#   python3 log_post.py list [--day 2026-12-05] [--platform youtube]
#   python3 log_post.py check --platform youtube --file PATH [--title TITLE]
#       exit 1 if that file already went out there. Pass --title too whenever the slot folder has
#       been rebuilt: the path is reused across days, the title is not.
#   python3 log_post.py check --platform tiktok --title 'سورة الرحمن 55:1-4'
#   python3 log_post.py claim --url URL --claimant NAME --content 'Al-Waqi'ah' [--matched Copyright] [--range '0:00-0:45']
#   python3 log_post.py claim --url URL --claim none            # the check ran and found no claim
#   python3 log_post.py skip --slot 20:00 --reason 'long dark by Main's decision' [--day 2026-12-10]
#       a slot deliberately not filled is written down with its reason, so the board and the digest
#       can tell a decision from a failure instead of trusting somebody's memory.
#   python3 log_post.py verify [--day 2026-12-05 | --days 3]   # re-check recent URLs are live
#
# Every row carries the day it aired and the ayah range it carried. Both used to be missing, and
# day_ranges.py read them to enforce the owner's no-repeat rule - a rule whose evidence nothing
# wrote (audit, Dec 10). The range comes from --surah/--a0/--a1 when given, else from the build.json
# beside the file, else from the title; `range_source` on the row says which.
#
# A copyright claim is a fact on the post, not a line in a report (Main, Dec 8). Every YouTube
# upload carries one from the Aaqib collection, it is what decides whether the channel can ever
# earn, and the owner will ask. Record it with --claim on `add`, or with `claim` after the fact.
# Never dispute it and never edit the audio to dodge it.
#
# posts.jsonl lives next to this script and is committed, so the record survives the sandbox.
# `check` matches on the file path when one is given, otherwise on the title, because the same
# surah and ayah range is what a duplicate post actually looks like.
import json, os, re, subprocess, sys, datetime, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'posts.jsonl')
PLATFORMS = ('youtube', 'tiktok', 'x', 'threads', 'pinterest', 'instagram', 'facebook')
# A skipped slot can be skipped everywhere at once - the 20:00 long on Dec 10 went out on no
# platform at all - so the skip record accepts 'all' where a post record does not.
SKIP_PLATFORMS = PLATFORMS + ('all',)


_NAME_CACHE = {}


def _names():
    """surah number -> name for all 114, from the local text.

    The rotation file only lists the chapters this engine plans to air, so Al-Kahf, Al-Fajr,
    Al-Jathiya and Al-Isra were unknown to a name lookup built from it and every title naming one
    of them came back with no range at all.
    """
    if _NAME_CACHE:
        return _NAME_CACHE
    out = {}
    base = os.environ.get('AYAT_DIR', '/downloads/ayat')
    for n in range(1, 115):
        try:
            j = json.load(open(os.path.join(base, 'text', '%03d.json' % n), encoding='utf-8'))
            nm = (j.get('data') or {}).get('name') or ''
        except (OSError, ValueError):
            nm = ''
        nm = re.sub(r'^\s*سوره\s*', '', _norm(nm))
        if nm:
            out[n] = nm
    try:
        q = json.load(open(os.path.join(HERE, 'surah_queue.json'), encoding='utf-8'))
        for e in q.get('rotation', []):
            out.setdefault(int(e['n']), _norm(e['name']))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    _NAME_CACHE.update(out)
    return _NAME_CACHE


# Titles are written with and without harakat, and the same chapter appears in both forms in the
# log (aired.py found that the hard way on Dec 10). Fold what only changes how a word is written.
_TASHKEEL = dict.fromkeys(
    list(range(0x064B, 0x0653)) + [0x0653, 0x0654, 0x0655, 0x0640, 0x0670]
    + list(range(0x06D6, 0x06EE)) + list(range(0x0610, 0x061B)))
_ALEF = {0x0622: 0x0627, 0x0623: 0x0627, 0x0625: 0x0627, 0x0671: 0x0627,
         0x0649: 0x064A, 0x0629: 0x0647}


def _norm(text):
    if not text:
        return ''
    t = unicodedata.normalize('NFKC', str(text))
    t = t.translate(_TASHKEEL).translate(_ALEF)
    return re.sub(r'\s+', ' ', t).strip()


def _ayah_count(n):
    """How many ayahs a chapter has, from the text this engine already downloaded."""
    p = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'text',
                     '%03d_text.json' % int(n))
    try:
        return len(json.load(open(p, encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        return None


def parse_range(title):
    """(surah, a0, a1) from a title such as 'سورة الواقعة 18-23' or 'سورة الملك 67:17-19'.

    A title that names only the chapter gives (surah, None, None); one that says 'كاملة' gives the
    whole chapter's range from the local text. Anything else gives (None, None, None): a range that
    cannot be read is left empty rather than guessed, because this feeds the no-repeat rule and a
    guessed range would either block a good build or let a repeat through.
    """
    nt = _norm(title)
    if not nt:
        return (None, None, None)
    tail = re.sub(r'^\s*سوره\s+', '', nt)
    # An explicit 'chapter:first-last' anywhere in the title settles it, whether or not the title
    # bothers to say 'سورة'.
    mn = re.search(r'(\d{1,3})\s*:\s*(\d{1,3})\s*[-–]\s*(\d{1,3})', tail)
    if mn:
        n, a0, a1 = int(mn.group(1)), int(mn.group(2)), int(mn.group(3))
        if 1 <= n <= 114 and a0 >= 1 and a1 >= a0:
            return (n, a0, a1)
    surah, rest = None, tail
    for n, name in _names().items():
        if not name:
            continue
        m = re.match(re.escape(name) + r'(?![\u0621-\u064A])', tail)
        if m:
            surah, rest = n, tail[m.end():]
            break
    if surah is None:
        return (None, None, None)
    first = re.split(r'[|｜,،]', rest)[0]
    if 'كامل' in first:
        c = _ayah_count(surah)
        return (surah, 1, c) if c else (surah, None, None)
    mr = re.search(r'(\d{1,3})\s*[-–]\s*(\d{1,3})', first)
    if not mr:
        return (surah, None, None)
    a0, a1 = int(mr.group(1)), int(mr.group(2))
    if a0 < 1 or a1 < a0:
        return (surah, None, None)
    return (surah, a0, a1)


def _range_fields(rec, args):
    """Put surah/a0/a1 and where they came from on the row. Never guesses a missing range."""
    got, src = None, None
    if args.get('surah'):
        try:
            s, a0, a1 = int(args['surah']), int(args.get('a0') or 0), int(args.get('a1') or 0)
        except (TypeError, ValueError):
            s = a0 = a1 = 0
        if s and a0 and a1:
            got, src = (s, a0, a1), 'args'
    if not got and rec.get('file'):
        # build.json beside the file is the range the build was really made from, not the range
        # somebody meant to build.
        b = os.path.join(os.path.dirname(rec['file']), 'build.json')
        try:
            j = json.load(open(b, encoding='utf-8'))
            if j.get('surah') and j.get('a0') and j.get('a1'):
                got, src = (int(j['surah']), int(j['a0']), int(j['a1'])), 'build.json'
        except (OSError, ValueError, TypeError, KeyError):
            pass
    if not got:
        got, src = parse_range(rec.get('title')), 'title'
    if not got or got[0] is None:
        return rec
    rec['surah'] = got[0]
    rec['range_source'] = src
    if got[1] is not None:
        rec['a0'], rec['a1'] = got[1], got[2]
    return rec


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
    """Record when a post actually went out, not when it was logged: accepts a full ISO stamp or
    a local HH:MM for today, because an upload that finished at 9:36 must not read as 9:56."""
    now = datetime.datetime.now().astimezone()
    if not value:
        return now.isoformat(timespec='seconds')
    if len(value) == 5 and value[2] == ':':
        h, m = (int(x) for x in value.split(':'))
        return now.replace(hour=h, minute=m, second=0, microsecond=0).isoformat(timespec='seconds')
    return datetime.datetime.fromisoformat(value).astimezone().isoformat(timespec='seconds')


def dims(path):
    """(width, height) of a render, or None when it cannot be read."""
    try:
        out = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                       '-show_entries', 'stream=width,height',
                                       '-of', 'csv=p=0', path], text=True)
        w, h = [int(x) for x in out.strip().split(',')[:2]]
        return (w, h)
    except Exception:
        return None


def shape_refusal(platform, kind, path, size, slot=None):
    """Why a YouTube post may not be logged from this file, or None when it is fine.

    Main, Dec 5: a landscape copy of a short is not Shorts-eligible, earned 3 views against the
    vertical upload's 1.2K, and cost an extra browser upload on the most fragile step we have. A
    prompt saying "upload once" is a habit; this is the refusal. It names the file, the measured
    size and the slot so the log says what happened without anyone reconstructing it.
    """
    if platform != 'youtube' or kind != 'short' or not size:
        return None
    w, h = size
    if h > w:
        return None
    return ('refusing to log a YouTube short from a landscape file: %s measures %dx%d and a short '
            'must be vertical. Slot %s. Upload the vertical file instead.'
            % (path or 'the file', w, h, slot or 'unknown'))


def _claim_from_args(args):
    """The claim as a fact on the post, from --claim or the structured --claim-* fields.

    `--claim none` records that the check ran and found nothing: an empty field and a clean check
    are different facts, and only one of them means the post is clear.
    """
    if args.get('claim') and args['claim'].strip().lower() in ('none', 'no', 'no claim', 'no-claim'):
        return {'claimed': False}
    fields = {}
    for key in ('claimant', 'content', 'matched', 'range', 'impact'):
        # main() strips the leading --, so the flags arrive as --claimant etc.; the prefixed
        # spelling is accepted too so a caller that passes them through keeps working.
        val = args.get(key) or args.get('claim-' + key)
        if val:
            fields[key] = val
    if not fields and not args.get('claim'):
        return None
    out = {'claimed': True}
    if args.get('claim'):
        out['detail'] = args['claim'].strip()
    out.update(fields)
    return out


def claims_map():
    """url -> the latest claim recorded for it, from the post row or a later claim row."""
    out = {}
    for r in rows():
        u = r.get('url')
        if not u:
            continue
        if r.get('status') == 'claim':
            out[u] = r.get('claim') or {'claimed': True}
        elif r.get('claim'):
            out[u] = r['claim']
    return out


def claim(args):
    """Record a copyright claim on a post that is already logged.

    Main, Dec 8: leave the claim alone, it is honest, and record it so the answer to "can this
    channel ever earn" lives with the post instead of in one report nobody reads again. The post
    row is never rewritten; the claim is a later row against the same url.
    """
    url = args.get('url')
    if not url:
        print('refusing a claim record with no url')
        return 2
    post = [r for r in rows() if r.get('url') == url and r.get('status') != 'claim']
    if not post:
        print('refusing to record a claim for a url that is not in the log:', url)
        return 2
    rec = {'at': _at(args.get('at')), 'platform': post[-1].get('platform'), 'url': url,
           'status': 'claim', 'claim': _claim_from_args(args) or {'claimed': True}}
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


def add(args):
    rec = {'at': _at(args.get('at'))}
    # The day it aired belongs on the row: day_ranges.py compares a new build against what aired
    # that day, and it read a field nothing wrote until this line existed.
    rec['day'] = args.get('day') or rec['at'][:10]
    url = args.get('url')
    if url and any(r.get('url') == url for r in rows()):
        print('already logged:', url)
        return 1
    for k in ('platform', 'url', 'file', 'title', 'kind', 'note'):
        if k in args and args[k]:
            rec[k] = args[k]
    _range_fields(rec, args)
    # Keep the caption with the post. A live link proves the post exists, not that it still says
    # what it should: on Dec 5 TikTok saved the hashtag line and dropped the title, and nothing in
    # the log could tell. `verify` now re-checks the stored caption against the live post.
    cap = args.get('caption')
    if args.get('caption-file'):
        try:
            with open(args['caption-file'], encoding='utf-8') as fh:
                cap = fh.read()
        except OSError as e:
            print('cannot read --caption-file:', e)
            return 2
    if cap:
        import captions
        try:
            captions.check_caption(cap, 'logged caption')
        except SystemExit as e:
            print(e)
            return 2
        rec['caption'] = cap.strip()
    # A Threads post with no video is a text post, and the log called those 'short' because that
    # was the default. Every coverage line that reads kind then counted a text post as a video
    # (auditor, Dec 11). The kind follows what the row actually carries.
    if rec.get('platform') == 'threads' and not rec.get('file'):
        if rec.get('kind') not in (None, 'text'):
            print('threads text post: kind %r recorded as text (no video is attached)'
                  % rec.get('kind'))
        rec['kind'] = 'text'
    cl = _claim_from_args(args)
    if cl:
        rec['claim'] = cl
    if rec.get('platform') not in PLATFORMS:
        print('unknown platform', rec.get('platform'), '- choose from', ', '.join(PLATFORMS))
        return 2
    if not rec.get('url'):
        print('refusing to log a post with no url: an unverified post is not a post')
        return 2
    size = dims(rec['file']) if rec.get('file') and rec.get('kind') == 'short' else None
    why = shape_refusal(rec.get('platform'), rec.get('kind'), rec.get('file'), size,
                        args.get('slot'))
    if why:
        print(why)
        return 2
    # A published video's background is retired for good (FORMAT.md rule 3), and this is the
    # moment it counts: a render that never ships has not used its footage. The record goes in
    # with the post, from the build folder's own base_ids.json, so nothing has to remember it.
    try:
        import backgrounds as BG
        tree = os.path.dirname(rec['file']) if rec.get('file') else ''
        ids_path = os.path.join(tree, 'base_ids.json') if tree else ''
        if ids_path and os.path.exists(ids_path):
            name = os.path.basename(tree)
            if name not in BG.published()['videos']:
                ids = json.load(open(ids_path, encoding='utf-8')).get('ids') or []
                BG.mark_published(name, ids, note=rec.get('platform') or '')
    except Exception as exc:                  # a registry write must not cost us the post record
        print('warning: could not record the background as published: %s' % exc)
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


def pause(args):
    """Record a deliberate pause on a platform, with the reason, so the log stays honest.

    Main, Dec 6: TikTok classes the account as automated, so browser uploads stop for three days.
    That is a decision, not a failure, and the board must not read it as a missing post or the
    digest as a broken upload.
    """
    rec = {'at': _at(args.get('at')), 'platform': args.get('platform', 'tiktok'),
           'status': 'paused', 'kind': args.get('kind', 'short')}
    for k in ('reason', 'slot', 'until'):
        if args.get(k):
            rec[k] = args[k]
    if not rec.get('reason'):
        print('refusing to record a pause with no reason: a silent skip reads as a failure')
        return 2
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


def skip(args):
    """Record a slot that was deliberately not filled, with the reason.

    Main, Dec 10: a skipped slot left no row at all, so the board could not tell a decision from a
    failure and the digest had to be trusted instead of read. The reason and the slot are required:
    a silent skip is the thing this exists to stop.
    """
    rec = {'at': _at(args.get('at')), 'status': 'skip',
           'platform': args.get('platform') or 'all'}
    rec['day'] = args.get('day') or rec['at'][:10]
    for k in ('slot', 'kind', 'reason', 'title'):
        if args.get(k):
            rec[k] = args[k]
    if not rec.get('slot'):
        print('refusing to record a skip with no slot: say which slot did not go out')
        return 2
    if not rec.get('reason'):
        print('refusing to record a skip with no reason: a silent skip reads as a failure')
        return 2
    if rec['platform'] not in SKIP_PLATFORMS:
        print('unknown platform', rec['platform'], '- choose from', ', '.join(SKIP_PLATFORMS))
        return 2
    _range_fields(rec, args)
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


def remove(args):
    """Record that a published post was taken down, with the reason and the URL.

    Dec 11: the owner had the split Kahf 1-33 removed from every platform. Without a row the log
    still read as four live posts, so the board and the digest would have gone on counting them.
    The original rows stay - they are what actually happened - and this marker sits beside them.
    """
    rec = {'at': _at(args.get('at')), 'status': 'removed',
           'platform': args.get('platform') or 'all', 'url': args.get('url')}
    rec['day'] = args.get('day') or rec['at'][:10]
    for k in ('reason', 'slot', 'kind', 'title'):
        if args.get(k):
            rec[k] = args[k]
    if not rec.get('url'):
        print('refusing to record a removal with no url: say which post came down')
        return 2
    if not rec.get('reason'):
        print('refusing to record a removal with no reason: a silent removal reads as a lost post')
        return 2
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, args, i = argv[1], {}, 2
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv):
            args[a[2:]] = argv[i + 1]; i += 2
        else:
            i += 1
    if cmd == 'add':
        return add(args)
    if cmd == 'pause':
        return pause(args)
    if cmd == 'skip':
        return skip(args)
    if cmd == 'remove':
        return remove(args)
    if cmd == 'claim':
        return claim(args)
    if cmd == 'list':
        sel = [r for r in rows()
               if ('day' not in args or r['at'].startswith(args['day']))
               and ('platform' not in args or r.get('platform') == args['platform'])]
        cm = claims_map()
        for r in sel:
            if r.get('status') == 'claim':
                continue
            if r.get('status') == 'skip':
                print('%s  %-10s SKIP  %-6s %s' % (r['at'][:16], r.get('platform', '?'),
                                                   r.get('slot', ''), r.get('reason', '')))
                continue
            c = cm.get(r.get('url')) or {}
            mark = 'CLAIM ' if c.get('claimed') else ('clear ' if c else '      ')
            print('%s  %-10s %s%s  %s' % (r['at'][:16], r.get('platform', '?'), mark,
                                          r.get('title', '')[:44], r.get('url', '')))
        print('%d post(s)' % len([r for r in sel
                                  if r.get('status') not in ('claim', 'skip')]))
        return 0
    if cmd == 'verify':
        import verify_post
        # The sweep itself is bounded, not only the length check: asking about every URL in the
        # log at once is the request pattern that got this address bot-checked on Dec 6, and a
        # month-old post is not where a truncation or a dead link shows up first.
        days = float(args.get('days') or 3)
        cutoff = (datetime.datetime.now().astimezone()
                  - datetime.timedelta(days=days)).isoformat()
        if 'day' in args:
            sel = [r for r in rows() if r['at'].startswith(args['day'])]
        else:
            sel = [r for r in rows() if r.get('at', '') >= cutoff]
        print('sweeping %d post(s) from %s; older rows are left alone (--days to widen)' %
              (len(sel), ('day ' + args['day']) if 'day' in args else 'the last %g day(s)' % days))
        seen, dead, unproven = set(), [], []
        recent = cutoff
        for r in sel:
            u = r.get('url')
            if not u or u in seen:
                continue
            seen.add(u)
            res = verify_post.check(u)
            bad = verify_post.caption_problem(res, r.get('caption')) if r.get('caption') else None
            if not bad and r.get('file') and res.get('platform') == 'youtube' \
                    and r.get('at', '') >= recent and os.path.exists(r['file']):
                # The row names the file that went out, so the log can prove the upload was not
                # truncated. A file the sandbox no longer has is skipped, not failed.
                exp = verify_post.file_duration(r['file'])
                p = verify_post.duration_problem(res, exp) if exp else 'could not read %s' % r['file']
                if p:
                    bad = 'published length: ' + p
                    res['state'] = 'duration unproven' if 'unproven' in p else 'duration mismatch'
            if bad:
                res['ok'] = False
                # Say which check failed: a length that could not be read is not a caption that
                # changed, and labelling it "caption mismatch" sent a reader looking at the words.
                res['state'] = res.get('state') if str(bad).startswith('published length') else 'caption mismatch'
                res['detail'] = bad
            print('%-9s %-16s %s' % (res['platform'], res['state'], u))
            if res.get('detail'):
                print('    %s' % res['detail'])
            if not res['ok']:
                # Unproven is not dead: TikTok's link answers 200 whether or not the video exists,
                # so it can never be proven this way and must never be reported as live either.
                (unproven if res.get('state') == 'unproven' else dead).append(u)
        if unproven:
            print('%d url(s) UNPROVEN, not live and not dead: %s' % (len(unproven), ', '.join(unproven)))
            print('    those need a browser look at the profile; a link check cannot settle them')
        print('%d url(s), %d not live or not carrying their caption' % (len(seen), len(dead)))
        return 1 if dead else 0
    if cmd == 'check':
        plat = args.get('platform')
        hit = []
        # A slot folder is reused: /downloads/ayat/surah56/s2/short_s2.mp4 held Al-Waqi'ah 57-62
        # when it went out on Dec 8 and holds 6-11 today, so a path alone says "already posted"
        # about a file that has never been anywhere. When a title comes with the path, both have
        # to match; the path alone still counts, with a note, for the case where it is all we have.
        for r in rows():
            if plat and r.get('platform') != plat:
                continue
            fm = bool(args.get('file')) and r.get('file') == args['file']
            tm = bool(args.get('title')) and r.get('title') == args['title']
            if args.get('title'):
                if fm and tm:
                    hit.append(r)
            elif fm or tm:
                hit.append(r)
        for r in hit:
            print('ALREADY POSTED %s -> %s' % (r['at'][:16], r['url']))
        if hit:
            return 1
        print('not posted before')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
