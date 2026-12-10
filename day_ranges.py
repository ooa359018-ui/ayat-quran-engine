"""The owner's no-repeat rule, enforced in code: an ayah may air once a day, never twice.

His words (Dec 8, via Main): more than one video may come from the same chapter in a day, but each
video must carry different ayahs, and no ayah may appear twice. Until this file existed the rule
was kept by somebody noticing, and noticing is not a mechanism.

Where the day's ranges come from - both, because either alone lies:
  * plan/<day>.json, which a build writes, plus each slot's build.json (the range it was really
    built from, not the range somebody meant to build);
  * posts.jsonl, which records what actually went out, in case a slot was built before the plan
    file existed.
A build is refused before a single frame is rendered when its range overlaps anything already on
the day. Rebuilding the same slot is not a clash: the same tag is skipped.
"""
import datetime, json, os

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
HERE = os.path.dirname(os.path.abspath(__file__))
# The log is a module attribute so a test can point it at its own file: the suite read the real
# posts.jsonl otherwise, and a row from a real day made "this slot may be rebuilt" fail.
LOG = os.path.join(HERE, 'posts.jsonl')


def _plan(day):
    p = os.path.join(D, 'plan', '%s.json' % day)
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def ranges_for_day(day=None):
    """Every ayah range already spoken for that day: [{'surah','a0','a1','tag','source'}]."""
    # A build made today for tomorrow's slot has to be judged against tomorrow's plan, not
    # tonight's. Without this, the Friday long could not be rendered on Thursday at all: the
    # guard read Thursday's shorts and refused. AYAT_DAY names the day the video will air.
    day = day or os.environ.get('AYAT_DAY') or datetime.date.today().isoformat()
    out = []
    for tag, folder in _plan(day).items():
        b = os.path.join(folder, tag, 'build.json')
        try:
            j = json.load(open(b, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        # A slot folder is keyed by surah and tag, not by date, so it holds whatever was built
        # there most recently: on Dec 10 the plan for the day still pointed at surah56/s1..s3,
        # which by then held Friday's ranges. A build.json that names a different day says nothing
        # about this one. One with no day is kept - unknown is not the same as elsewhere.
        owner = j.get('day')
        if owner and day and owner != day:
            continue
        out.append({'surah': j.get('surah'), 'a0': j.get('a0'), 'a1': j.get('a1'),
                    'tag': tag, 'source': b})
    # What actually published, in case a slot was built before the plan file was kept.
    try:
        for line in open(LOG, encoding='utf-8'):
            r = json.loads(line)
            if r.get('status') in ('claim', 'paused', 'skip'):
                # A skipped slot is a decision that something did NOT air. Counting it would block
                # the very range the next build is allowed to use.
                continue
            if r.get('day') != day:
                continue
            if r.get('surah') and not (r.get('a0') and r.get('a1')):
                # A row that names a chapter and no range could have carried any ayah of it, so it
                # is treated as the whole chapter. Skipping it - which is what happened until now -
                # made the owner's no-repeat rule blind to every post whose title named only the
                # chapter (auditor, Dec 11). Fail closed: the build is refused and says why.
                key = (r['surah'], 'unknown')
                if not any(x.get('surah') == r['surah'] and x.get('a0') == 1
                           and x.get('a1', 0) >= 999 for x in out if x['source'] == 'posts.jsonl'):
                    out.append({'surah': r['surah'], 'a0': 1, 'a1': 999,
                                'tag': r.get('slot') or 'published', 'source': 'posts.jsonl',
                                'range_unknown': True})
                continue
            if r.get('surah') and r.get('a0') and r.get('a1'):
                # One video lands on several platforms, so the same range appears three or four
                # times. It aired once; count it once.
                key = (r['surah'], r['a0'], r['a1'])
                if any((x['surah'], x['a0'], x['a1']) == key for x in out
                       if x['source'] == 'posts.jsonl'):
                    continue
                out.append({'surah': r['surah'], 'a0': r['a0'], 'a1': r['a1'],
                            'tag': r.get('slot') or 'published', 'source': 'posts.jsonl'})
    except (OSError, ValueError):
        pass
    return out


def clashes(surah, a0, a1, day=None, tag=None):
    """Ranges on the same day that share an ayah with this one, ignoring this slot's own tag."""
    hits = []
    for r in ranges_for_day(day):
        if tag and r['tag'] == tag:
            continue
        if r['surah'] != surah:
            continue
        if a0 <= r['a1'] and r['a0'] <= a1:
            hits.append(r)
    return hits


def check_free(surah, a0, a1, day=None, tag=None):
    """Refuse a build whose ayahs already aired today. Raises SystemExit with the clash named."""
    hits = clashes(surah, a0, a1, day, tag)
    if hits:
        # One build can be opened by a decision the owner actually made, and only by naming that
        # decision on the command line. The Friday long is the whole of Al-Kahf, and the day's own
        # Kahf parts come from the same chapter by design: on Dec 10 23:41 Main decided that the
        # Friday 20:00 long airs as the full chapter. A silent exception would make the rule
        # unenforceable, so the reason is required, printed with what it shares, and written into
        # build.json.
        reason = (os.environ.get('AYAT_REPEAT_OK') or '').strip()
        if reason:
            print('repeat allowed by a recorded decision: %s' % reason, flush=True)
            print('  it shares ayahs with: %s'
                  % ', '.join('%s %d-%d (%s)' % (h['surah'], h['a0'], h['a1'], h['tag'])
                              for h in hits), flush=True)
            return True
        raise SystemExit(
            'refused: %s %d-%d shares ayahs with what is already on %s: %s. The owner\'s rule is '
            'that no ayah airs twice in a day - build a different range or a different chapter.'
            % (surah, a0, a1, day or os.environ.get('AYAT_DAY') or datetime.date.today().isoformat(),
               ', '.join('%s %d-%d (%s)' % (h['surah'], h['a0'], h['a1'], h['tag']) for h in hits)))
    return True
