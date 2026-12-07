# The record of which chapters have word timings, and the gate's own numbers for each.
#
#   python3 aaqib_cache.py --list
#   python3 aaqib_cache.py --get 67
#   python3 aaqib_cache.py --set 67 --status accepted --timings aaqib_67.json --gate gate_67.json
#   python3 aaqib_cache.py --set 67 --status unaligned
#   python3 aaqib_cache.py --verify
#
# Why this exists: a chapter with timings and a chapter without them look identical in a directory
# listing, and the difference decides whether a long video can be built at all. So the state lives
# in one file, keyed by chapter, and "accepted" cannot be written without a gate report that says
# it passed at a bar no looser than 400 ms. The gate is the judge; this file only remembers.
#
# Every accepted entry carries the hashes of the three things it depends on - the audio, the text
# and the timings - so --verify can prove the entry still describes what is on disk. A re-cut audio
# file or a rebuilt text cache invalidates the entry instead of silently reusing stale timings.
import json, os, sys, hashlib, datetime

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
CACHE = os.path.join(D, 'aaqib_cache')
MAN = os.path.join(CACHE, 'manifest.json')
BAR = 400
STATES = ('unaligned', 'aligning', 'accepted', 'rejected')


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def sha(p):
    if not p or not os.path.exists(p):
        return None
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def audio_manifest():
    p = os.path.join(D, 'aaqib', 'manifest.json')
    if not os.path.exists(p):
        return {}
    return json.load(open(p, encoding='utf-8'))


def load():
    if os.path.exists(MAN):
        return json.load(open(MAN, encoding='utf-8'))
    return {'_note': 'accepted = gate passed at <=%d ms; see aaqib_accept.py' % BAR}


def save(m):
    os.makedirs(CACHE, exist_ok=True)
    json.dump(m, open(MAN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)


def key(n):
    return '%03d' % int(n)


def text_path(n):
    return os.path.join(D, 'text', '%s_text.json' % key(n))


def read_gate(p, exception=None):
    """A gate report is aaqib_accept.py's own output. Only its numbers are trusted here.

    A report that failed is refused, with one door: --exception, which records the owner's decision
    and its measured reason on the entry. The gate's own verdict stays on the record as failed - an
    exception is not a rewrite of the numbers, it is a note saying a human read them and decided.
    Dec 7: three joins across 036 and 056 sit where the recitation has no pause to land in, and the
    owner's side accepted them with the audio measured at each join."""
    g = json.load(open(p, encoding='utf-8'))
    if not isinstance(g, dict):
        raise SystemExit('gate report %s is not an object' % p)
    bar = g.get('bar_ms', g.get('bar'))
    passed = g.get('passed', g.get('pass'))
    if bar is None or passed is None:
        raise SystemExit('gate report %s carries no bar/passed: keys %s' % (p, sorted(g)))
    if int(bar) > BAR:
        raise SystemExit('gate report bar %s ms is looser than the %d ms bar; refusing' % (bar, BAR))
    if not passed:
        if not exception:
            raise SystemExit('gate report says the timings did not pass; refusing to cache them. '
                             'An owner decision to accept anyway needs --exception with its reason')
        g['accepted_by_exception'] = exception
    return g


def set_entry(n, status, timings=None, gate=None, note=None, exception=None):
    if status not in STATES:
        raise SystemExit('status must be one of %s' % (STATES,))
    m = load()
    k = key(n)
    e = m.get(k, {'surah': int(n)})
    e['status'] = status
    e['updated_at'] = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    if note:
        e['note'] = note
    if status == 'accepted':
        if not timings or not gate:
            raise SystemExit('accepted needs --timings and --gate; an acceptance without the gate '
                             'numbers is a guess, and a guess is what this file exists to prevent')
        if exception and not note:
            raise SystemExit('an exception needs --note: the reasoning is the point of it, and a '
                             'chapter accepted on an exception with no reason is a waiver')
        g = read_gate(gate, exception)
        audio = g.get('audio') or opt('--audio')
        if not audio:
            raise SystemExit('gate report names no audio and --audio was not given')
        e['timings'] = {'path': os.path.abspath(timings), 'sha256': sha(timings)}
        e['audio'] = {'path': os.path.abspath(audio), 'sha256': sha(audio)}
        e['text'] = {'path': text_path(n), 'sha256': sha(text_path(n))}
        if not e['text']['sha256']:
            raise SystemExit('no text cache for surah %s: run quran_text.py --build --surah %s' % (k, n))
        # The timings are only good for the audio they were measured on. If the audio manifest
        # knows this chapter, the gate must have been run on that exact file, or the acceptance is
        # about a different recording than the one that will be built.
        am = audio_manifest()
        known = (am.get(key(n)) or {}).get('sha256')
        if known:
            if e['audio']['sha256'] != known:
                raise SystemExit('%s: the gate was run on %s (%s), but the audio manifest has %s '
                                 '(%s). Refusing: the timings do not belong to the file that would be built'
                                 % (k, audio, (e['audio']['sha256'] or '')[:12], am[key(n)].get('path'),
                                    known[:12]))
            e['audio']['matches_manifest'] = True
        else:
            e['audio']['matches_manifest'] = None
        e['gate'] = {kk: g.get(kk) for kk in
                     ('bar_ms', 'bar', 'passed', 'pass', 'max_drift_ms', 'drift_ms',
                      'joins_ok', 'joins_total', 'probes', 'run_at', 'tool')}
        e['gate'] = {kk: v for kk, v in e['gate'].items() if v is not None}
        if exception:
            e['accepted_by_exception'] = exception
        # A snap is an edge correction, and the gate report carries its own account of itself. An
        # acceptance that leans on a snapped real miss has to say so: without an exception on the
        # record the chapter goes back for a re-run, whatever the gate's verdict line says.
        sn = g.get('snap')
        if sn:
            if sn.get('over_bound') and not sn.get('exception'):
                raise SystemExit('%s: the timings carry a snapped move of %s ms, past the %s ms '
                                 'limit, and no exception is recorded. A re-run is the answer, not '
                                 'an acceptance' % (k, [o.get('ms') for o in sn['over_bound']],
                                                    sn.get('moves_max_ms')))
            if sn.get('exception') and not note:
                e['note'] = 'accepted on a snap over the limit: %s' % sn['exception']
            e['snap'] = {kk: sn.get(kk) for kk in
                         ('count', 'total_words', 'max_move_ms', 'over_bound', 'exception')}
    m[k] = e
    save(m)
    return e


def show(n):
    m = load()
    e = m.get(key(n))
    if not e:
        print('%s  not in the cache (never aligned)' % key(n))
        return
    print(json.dumps(e, ensure_ascii=False, indent=1, sort_keys=True))


def listing():
    m = load()
    am = audio_manifest()
    print('surah  status      timings  gate        audio  licence')
    for n in range(1, 115):
        e = m.get(key(n), {})
        st = e.get('status', '-')
        t = 'yes' if e.get('timings', {}).get('sha256') else '-'
        g = ''
        if e.get('gate'):
            g = '%s/%s' % (e['gate'].get('joins_ok', '?'), e['gate'].get('joins_total', '?'))
        a = 'yes' if e.get('audio', {}).get('sha256') else '-'
        if st == '-':
            continue
        lic = (am.get(key(n)) or {}).get('licence', '-')
        print('%5s  %-10s  %-7s  %-10s  %-5s  %s' % (key(n), st, t, g, a, lic))


def verify():
    m = load()
    bad, ok, exceptions = [], 0, []
    for k, e in sorted(m.items()):
        if k.startswith('_'):
            continue
        if e.get('status') != 'accepted':
            continue
        for part in ('audio', 'text', 'timings'):
            d = e.get(part) or {}
            p = d.get('path')
            if not p:
                bad.append('%s: accepted with no %s recorded' % (k, part))
                continue
            if not os.path.exists(p):
                bad.append('%s: %s is gone (%s)' % (k, part, p))
                continue
            if sha(p) != d.get('sha256'):
                bad.append('%s: %s changed since acceptance (%s)' % (k, part, p))
        known = (audio_manifest().get(k) or {}).get('sha256')
        if known and (e.get('audio') or {}).get('sha256') != known:
            bad.append('%s: accepted timings belong to different audio than the manifest has' % k)
        g = e.get('gate') or {}
        bar = g.get('bar_ms', g.get('bar'))
        if bar is None or int(bar) > BAR:
            bad.append('%s: accepted at bar %s' % (k, bar))
        if g.get('passed', g.get('pass')) is not True:
            # An owner exception is not a silent pass: set_entry only writes one with a reason, and
            # the gate's own verdict stays failed on the entry. So it is reported as an exception,
            # not as a bad chapter - and an entry that claims neither stays bad.
            if e.get('accepted_by_exception') and e.get('note'):
                exceptions.append('%s: %s' % (k, e['accepted_by_exception']))
            else:
                bad.append('%s: accepted without a passing gate' % k)
        if not bad or bad[-1].split(':')[0] != k:
            ok += 1
    print('accepted chapters: %d' % ok)
    for x in exceptions:
        print('EXCEPTION ' + x)
    if bad:
        for b in bad:
            print('BAD ' + b)
        raise SystemExit(1)
    print('every accepted chapter still matches its audio, text and timings')


if __name__ == '__main__':
    if '--verify' in sys.argv:
        verify()
    elif '--list' in sys.argv:
        listing()
    elif '--get' in sys.argv:
        show(opt('--get'))
    elif '--set' in sys.argv:
        e = set_entry(opt('--set'), opt('--status'), opt('--timings'), opt('--gate'), opt('--note'),
                      opt('--exception'))
        print(json.dumps(e, ensure_ascii=False, indent=1, sort_keys=True))
    else:
        raise SystemExit(__doc__ if False else 'usage: --list | --get N | --set N --status S [--timings F --gate F] | --verify')
