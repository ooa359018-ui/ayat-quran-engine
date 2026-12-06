# The audio route for Aaqib Azeez chapters, with the licence recorded per chapter.
#
#   python3 aaqib_audio.py --plan                 # build audio/manifest.json from the two archives
#   python3 aaqib_audio.py --fetch 36             # download one chapter and record its sha256
#   python3 aaqib_audio.py --fetch-missing        # every chapter in the plan that is not on disk
#   python3 aaqib_audio.py --verify               # every chapter present, hashed and licensed
#
# Why per chapter: the recordings are not one licence. 92 chapters are published under CC0 1.0 and
# 21 under CC BY-SA 4.0, in two separate archive.org items, and one chapter (Al-Qasas 28) is in
# neither. A single "Aaqib is CC0" line in a note is wrong for 21 chapters, and share-alike is not
# a detail: it decides what a video built from that audio may be. So the licence is recorded next
# to the file, from the item it came out of, and --verify refuses a chapter with no licence entry.
import json, os, re, sys, hashlib, subprocess, datetime, urllib.request

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
AUD = os.path.join(D, 'aaqib')
MAN = os.path.join(AUD, 'manifest.json')
ITEMS = {
    'quran-murattal-aaqib-azeez-cc0': 'CC0-1.0',
    'quran-murattal-aaqib-azeez-by-sa': 'CC-BY-SA-4.0',
}
LICENCE_URL = {
    'CC0-1.0': 'https://creativecommons.org/publicdomain/zero/1.0/',
    'CC-BY-SA-4.0': 'https://creativecommons.org/licenses/by-sa/4.0/',
}
ATTRIBUTION = {
    'CC0-1.0': 'Aaqib Azeez (CC0 1.0, no attribution required)',
    'CC-BY-SA-4.0': 'Aaqib Azeez, CC BY-SA 4.0',
}


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def dur(p):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                 '-of', 'csv=p=0', p], capture_output=True, text=True).stdout.strip() or 0)


def load():
    if os.path.exists(MAN):
        return json.load(open(MAN, encoding='utf-8'))
    return {}


def save(m):
    os.makedirs(AUD, exist_ok=True)
    json.dump(m, open(MAN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)


def item_meta(ident):
    p = os.path.join(AUD, 'meta_%s.json' % ident)
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    raw = urllib.request.urlopen('https://archive.org/metadata/%s' % ident, timeout=60).read()
    open(p, 'wb').write(raw)
    return json.loads(raw)


def plan():
    m = load()
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    for ident, lic in ITEMS.items():
        d = item_meta(ident)
        md = d.get('metadata', {})
        if md.get('licenseurl') and md['licenseurl'] != LICENCE_URL[lic]:
            raise SystemExit('%s says licence %s, expected %s' % (ident, md.get('licenseurl'), LICENCE_URL[lic]))
        n = 0
        for f in d.get('files', []):
            mm = re.match(r'^(\d{3})\.mp3$', f.get('name', ''))
            if not mm:
                continue
            s = int(mm.group(1))
            e = m.setdefault('%03d' % s, {'surah': s})
            e['licence'] = lic
            e['licence_url'] = LICENCE_URL[lic]
            e['attribution'] = ATTRIBUTION[lic]
            e['source_identifier'] = ident
            e['source_url'] = 'https://archive.org/download/%s/%s' % (ident, f['name'])
            e['source_bytes'] = int(f.get('size', 0))
            e['planned_at'] = now
            n += 1
        print('%s -> %s: %d chapters' % (ident, lic, n))
    save(m)
    have = sorted(k for k, v in m.items() if v.get('sha256'))
    print('plan: %d chapters, %d already downloaded' % (len(m), len(have)))


def fetch_one(s, m):
    k = '%03d' % s
    e = m.get(k)
    if not e or not e.get('source_url'):
        raise SystemExit('%s is not in the plan (run --plan first), or it is not published' % k)
    p = os.path.join(AUD, '%s.mp3' % k)
    tmp = p + '.part'
    if os.path.exists(p) and os.path.getsize(p) == e.get('source_bytes'):
        pass
    else:
        subprocess.run(['curl', '-sSL', '--fail', '-o', tmp, e['source_url']], check=True)
        if os.path.getsize(tmp) != e['source_bytes']:
            raise SystemExit('%s: got %d bytes, archive says %d' % (k, os.path.getsize(tmp), e['source_bytes']))
        os.replace(tmp, p)
    e['path'] = p
    e['bytes'] = os.path.getsize(p)
    e['sha256'] = sha(p)
    e['duration'] = dur(p)
    e['downloaded_at'] = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    save(m)
    print('%s  %6.1f MB  %7.1f s  %s  %s' % (k, e['bytes'] / 1e6, e['duration'], e['licence'], e['sha256'][:16]))


def fetch_missing():
    m = load()
    if not m:
        raise SystemExit('no plan: run --plan first')
    todo = [int(k) for k, v in sorted(m.items()) if not v.get('sha256')]
    print('%d chapters to fetch' % len(todo))
    for s in todo:
        try:
            fetch_one(s, m)
        except Exception as ex:
            print('FAILED %03d: %s' % (s, ex))


# Main's rule, Dec 6 15:48: the 92 CC0 chapters are the universe. A CC BY-SA chapter is not
# shipped on a credit-only reading, because ShareAlike would attach to the video built from it and
# the channel has no delivery route that satisfies it. Credit is not a licence.
PUBLISHABLE = ('CC0-1.0',)


def refuse_unless_publishable(chapter):
    """Stop a build whose chapter cannot be published, and say which rule refused it.

    Called before anything is cut or rendered, so a chapter that cannot air never becomes a
    finished file somebody might upload. A chapter with no licence record is refused as well: an
    unrecorded licence is not a permissive one.
    """
    k = '%03d' % int(chapter)
    e = (load() or {}).get(k) or {}
    lic = e.get('licence')
    if lic in PUBLISHABLE:
        return
    if lic == 'CC-BY-SA-4.0':
        raise SystemExit(
            'chapter %s is CC BY-SA 4.0, so it is off the rotation: ShareAlike would attach to '
            'the video built from it and the channel has no delivery route that satisfies it. '
            'Credit is not a licence, and a credit line is not permission. Use a CC0 chapter.' % k)
    raise SystemExit(
        'chapter %s has no publishable licence recorded (%r), so a video built from it would have '
        'unknown terms: refusing to build it. Record the licence with aaqib_audio.py --plan.' %
        (k, lic))


def verify(require_all=False):
    # A verify that fails because 100 chapters have not been downloaded yet is a verify nobody
    # runs. Coverage is reported; it is only a failure when the caller asks for all of it. What is
    # always a failure: a chapter that claims to be on disk and is not, a file whose bytes changed,
    # a licence missing or disagreeing with the archive item it came from.
    m = load()
    if not m:
        raise SystemExit('no plan: run --plan first')
    bad = []
    on_disk = []
    for n in range(1, 115):
        k = '%03d' % n
        e = m.get(k)
        if not e:
            continue
        if not e.get('licence') or e['licence'] not in LICENCE_URL:
            bad.append('%s: no licence recorded' % k)
        p = e.get('path')
        if not p:
            continue
        if not os.path.exists(p):
            bad.append('%s: recorded at %s but the file is gone' % (k, p))
            continue
        if sha(p) != e.get('sha256'):
            bad.append('%s: file changed since download' % k)
            continue
        on_disk.append(k)
        ident = e.get('source_identifier')
        if ident:
            meta_p = os.path.join(AUD, 'meta_%s.json' % ident)
            if not os.path.exists(meta_p):
                bad.append('%s: no cached metadata for %s, licence cannot be re-checked' % (k, ident))
            else:
                md = json.load(open(meta_p, encoding='utf-8')).get('metadata', {})
                want = LICENCE_URL.get(e['licence'])
                if md.get('licenseurl') and want and md['licenseurl'] != want:
                    bad.append('%s: recorded %s but %s says %s' % (k, e['licence'], ident, md['licenseurl']))
    covered = sorted(int(k) for k in m)
    missing = [n for n in range(1, 115) if n not in covered]
    cc0 = sum(1 for v in m.values() if v.get('licence') == 'CC0-1.0')
    bysa = sum(1 for v in m.values() if v.get('licence') == 'CC-BY-SA-4.0')
    print('planned %d chapters: %d CC0, %d CC BY-SA' % (len(covered), cc0, bysa))
    print('on disk %d of %d' % (len(on_disk), len(covered)))
    print('not published anywhere: %s' % (', '.join('%03d' % n for n in missing) or 'none'))
    if require_all:
        todo = [k for k in ('%03d' % n for n in covered) if k not in on_disk]
        if todo:
            bad.append('--require-all: %d planned chapters are not downloaded (%s%s)'
                       % (len(todo), ', '.join(todo[:8]), ' ...' if len(todo) > 8 else ''))
    if bad:
        for b in bad:
            print('BAD ' + b)
        raise SystemExit(1)
    print('every downloaded chapter is hashed, licensed and agrees with its archive item')


def credit_for(n):
    """The attribution a caption must carry for this chapter, or None when none is required.

    None means the licence is recorded and requires no credit. A chapter the plan does not know
    raises instead of returning None, because "no credit needed" and "no licence known" must not
    look the same to a caller: Al-Qasas 28 is in neither archive, so a caption for it has no
    licence to satisfy and should never be built in the first place."""
    e = load().get('%03d' % int(n))
    if not e:
        raise SystemExit('%03d has no recorded licence (not published under either archive item); '
                         'refusing to decide whether a credit is required' % int(n))
    if e.get('licence') == 'CC0-1.0':
        return None
    return e.get('attribution') or ATTRIBUTION.get(e.get('licence'))


def credit(n):
    """The exact words a caption needs for this chapter, or a plain statement that none are."""
    m = load()
    e = m.get('%03d' % int(n))
    if not e:
        raise SystemExit('%03d is not in the plan: run --plan first' % int(n))
    lic = e.get('licence')
    if lic == 'CC0-1.0':
        print('no attribution required (%s, %s)' % (lic, e.get('source_url')))
    else:
        print(e.get('attribution') or ATTRIBUTION.get(lic, lic))
        print('licence: %s' % e.get('licence_url'))


if __name__ == '__main__':
    if '--plan' in sys.argv:
        plan()
    elif '--fetch' in sys.argv:
        m = load()
        fetch_one(int(opt('--fetch')), m)
    elif '--fetch-missing' in sys.argv:
        fetch_missing()
    elif '--verify' in sys.argv:
        verify('--require-all' in sys.argv)
    elif '--credit' in sys.argv:
        credit(opt('--credit'))
    else:
        raise SystemExit('usage: --plan | --fetch N | --fetch-missing | --verify [--require-all] | --credit N')
