# One slot, certified before anything is uploaded.
#
#   python3 slot.py --slot 05:00 [--day 2026-12-09]
#   python3 slot.py status [--day 2026-12-09]
#
# Why this exists: every guard in this repo only protects a slot if something on the slot's own
# path calls it. Until now the chain was a prompt telling whoever woke at 4:30 to run preflight and
# to stop if it did not say READY. A prompt is a habit, not a guarantee: edit one line and the
# check silently stops happening while everything still looks fine. This is the call the slot
# makes itself.
#
# It does not upload. The upload is browser work and stays with whoever runs the slot; what this
# certifies is that the file is allowed to go, and it records the verdict either way so a slot that
# never ran is visible in the digest as a missing row rather than assumed to have worked.
#
# Exit 0 = certified READY, safe to upload. Exit 1 = blocked or refused, do not upload.
import re, datetime, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prep
from preflight import clean_upload_copy

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'slots_log.jsonl')
CAPTION_FIELDS = prep.CAPTION_FIELDS


def log(row):
    """Append one row per attempt. The log is the answer to "did the slot run at all?"."""
    row['ts'] = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    try:
        with open(LOG, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    except Exception as exc:                      # never let logging stop a slot
        print('  warning: could not write %s: %s' % (LOG, exc))


def preflight(video, kind, title):
    """Run the real preflight and return (ok, its output). READY is the only pass."""
    cmd = [sys.executable, os.path.join(HERE, 'preflight.py'), video, '--kind', kind,
           '--title', title]
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or '') + (r.stderr or '')
    # The last word has to be preflight's own READY, not a line that happens to contain it.
    ok = r.returncode == 0 and any(ln.strip() == 'READY' for ln in out.splitlines())
    return ok, out


RANGE_RE = re.compile(r'(\d+)\s*-\s*(\d+)')


def title_range(title):
    """The ayah range a title claims, or None when it names the whole surah."""
    m = RANGE_RE.search(title or '')
    return (int(m.group(1)), int(m.group(2))) if m else None


def build_range(video):
    """The ayah range the file beside it says it was built for, or None if it was never recorded."""
    p = os.path.join(os.path.dirname(video), 'build.json')
    if not os.path.exists(p):
        return None
    try:
        d = json.load(open(p, encoding='utf-8'))
    except Exception:
        return None
    if d.get('a0') and d.get('a1'):
        return (int(d['a0']), int(d['a1']))
    return None


def range_blockers(video, title):
    """A title naming ayat the video does not contain must not certify.

    The name is the only thing a viewer sees before pressing play: a 5-8 video titled 9-15 is a
    wrong claim about the Quran, not a typo. Silent when either side is unknown, because a missing
    build.json is not evidence of a mismatch.
    """
    want, got = build_range(video), title_range(title)
    if not want or not got or want == got:
        return []
    return ['title says ayahs %d-%d but the video was built for %d-%d'
            % (got[0], got[1], want[0], want[1])]


def run(day, slot):
    slots = {s[0]: s for s in prep.SLOTS}
    if slot not in slots:
        print('unknown slot %s, choose from %s' % (slot, ', '.join(slots)))
        return 1
    _, kind, rel, prefix = slots[slot]
    media_dir, why = prep.surah_dir(day)
    if not media_dir:
        print('%s %s BLOCKED  %s' % (day, slot, why))
        log({'day': day, 'slot': slot, 'kind': kind, 'status': 'blocked', 'why': why})
        return 1
    captions = '/downloads/ayat/captions/%s' % day
    video = os.path.join(media_dir, rel)
    title_path = '%s_%s_title.txt' % (captions, prefix)
    title = open(title_path, encoding='utf-8').read().strip() if os.path.exists(title_path) else ''
    blockers, line = prep.check_slot(slot, kind, rel, prefix, media_dir, captions)
    blockers = list(blockers) + range_blockers(video, title)
    # Main, Dec 6: the audio floor is part of the certification, not a second opinion. The floor
    # landed in prep's board at 07:25 today and slot.py went on certifying the 47 kbps Yasin long
    # READY for four hours, so the noon slot would have uploaded a file the evening board refuses.
    # Anything the board would block must stop the certification too, or "CERTIFIED READY" only
    # means the checks that existed when the rule was written.
    if kind == 'long' and os.path.exists(video):
        _, ak = prep.stream_kbps(video)
        floor = prep.audio_floor_blocker(kind, ak)
        if floor:
            blockers = list(blockers) + [floor]
    print(line)
    base = {'day': day, 'slot': slot, 'kind': kind, 'file': video,
            'surah': why, 'title': title}
    if blockers:
        print('BLOCKED - do not upload')
        for b in blockers:
            print('  -', b)
        log(dict(base, status='blocked', blockers=blockers))
        return 1
    ok, out = preflight(video, kind, title)
    for ln in out.splitlines():
        if ln.startswith('audio:') or ln.strip().startswith('-') or 'WARN' in ln:
            print('  ' + ln.strip())
    if not ok:
        print('REFUSED - preflight did not say READY, do not upload')
        log(dict(base, status='refused', preflight=out.strip().splitlines()[-6:]))
        return 1
    print('CERTIFIED READY for %s' % slot)
    # Which platforms this slot must NOT post to is part of the certification, not a footnote in a
    # report: on Dec 9 the 10:00 short is the TikTok probe while 05:00 and 12:00 stay off, and a
    # slot that only reads the file paths would post to all three.
    try:
        pl = prep.pause_line()
    except Exception as exc:
        pl = 'platform pause state unreadable (%s): check tiktok_pause.json before uploading' % exc
    if pl:
        print('platform: ' + pl)
    # The measured numbers go in the log, not only on the screen: the digest quotes
    # `slot.py status`, and a status line without a duration cannot show that a short is under
    # the 60 s line that now decides whether it may be uploaded at all.
    info = prep.probe(video) if hasattr(prep, 'probe') else {}
    log(dict(base, status='ready',
             dur=round(info.get('duration') or 0, 1),
             w=info.get('width'), h=info.get('height'),
             mb=round(os.path.getsize(video) / 1e6, 1) if os.path.exists(video) else None))
    print('upload: %s' % video)
    # The uploaded file's name is what TikTok drops into the caption box. preflight makes the
    # clean copy, but a copy nobody names is a copy nobody uploads: this is the line the slot
    # reads, so the certification and the upload path cannot disagree.
    clean = clean_upload_copy(video, title)
    if clean != video:
        print('upload name (TikTok takes the file name into the caption box): %s' % clean)
    print('captions: %s_%s_{title,youtube_description,tiktok,x}.txt' % (captions, prefix))
    return 0


def status(day):
    """What each slot did today, so a slot that never ran shows as a missing row."""
    rows = []
    if os.path.exists(LOG):
        for ln in open(LOG, encoding='utf-8'):
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get('day') == day:
                rows.append(r)
    seen = {}
    for r in rows:
        seen[r.get('slot')] = r                     # newest wins, the log is append-only
    for slot, kind, rel, prefix in prep.SLOTS:
        r = seen.get(slot)
        if not r:
            print('%s  %-5s NO RUN   the slot never certified itself' % (slot, kind))
            continue
        extra = ''
        # A stored READY row is re-graded against today's rules: the row records what was true when
        # it was written, and the file may have been packed before a rule existed.
        stale = None
        if r.get('status') == 'ready' and kind == 'long':
            f = r.get('file') or ''
            if f and os.path.exists(f):
                _, ak = prep.stream_kbps(f)
                stale = prep.audio_floor_blocker(kind, ak)
        if stale:
            print('%s  %-5s UNDER FLOOR  %s' % (slot, kind, stale[:110]))
            continue
        if r.get('status') == 'ready':
            # duration and dimensions beside the name, because the 60 s line is a verdict now.
            # Measured from the file when it is still here: a row logged before the numbers were
            # recorded printed the bare filename, which is exactly the line that cannot show a
            # short is under 60 s. A ready row whose file has vanished says so.
            f = r.get('file') or ''
            dur, w, h, mb = r.get('dur'), r.get('w'), r.get('h'), r.get('mb')
            if f and os.path.exists(f):
                info = prep.probe(f)
                dur = round(info.get('duration') or 0, 1) or dur
                w = info.get('width') or w
                h = info.get('height') or h
                mb = round(os.path.getsize(f) / 1e6, 1)
            if dur:
                extra = '  %6.1fs %sx%s %5.1f MB  %s' % (
                    dur, w or '?', h or '?', mb or 0, os.path.basename(f))
                if kind == 'long' and f and os.path.exists(f):
                    # Main, Dec 6: the digest has to show when the size cap forced the audio down.
                    vk, ak = prep.stream_kbps(f)
                    if vk and ak:
                        extra += '  audio %dk video %dk' % (ak, vk)
            elif f and not os.path.exists(f):
                extra = '  FILE MISSING: %s' % os.path.basename(f)
            else:
                extra = '  %s' % os.path.basename(f)
        elif r.get('blockers'):
            extra = '  ' + '; '.join(r['blockers'])[:110]
        print('%s  %-5s %-8s %s%s' % (slot, kind, r.get('status', '?').upper(),
                                      r.get('ts', '')[11:16], extra))
    try:
        pl = prep.pause_line()
    except Exception as exc:
        pl = 'platform pause state unreadable (%s)' % exc
    if pl:
        print('platform: ' + pl)
    return 0


def main(argv):
    a, opt, i = [], {}, 1
    while i < len(argv):
        x = argv[i]
        if x.startswith('--') and '=' in x:
            k, v = x.lstrip('-').split('=', 1); opt[k] = v; i += 1
        elif x.startswith('--') and i + 1 < len(argv):
            opt[x[2:]] = argv[i + 1]; i += 2
        else:
            a.append(x); i += 1
    day = opt.get('day') or datetime.date.today().isoformat()
    if a and a[0] == 'status':
        return status(day)
    slot = opt.get('slot') or (a[0] if a else None)
    if not slot:
        print(__doc__ or 'usage: slot.py --slot 05:00 [--day YYYY-MM-DD] | slot.py status')
        return 2
    return run(day, slot)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
