# Uthmani text for every chapter, from one recorded source, in the shape the aligners eat.
#
#   python3 quran_text.py --build            # text/NNN.json -> text/NNN_text.json for all 114
#   python3 quran_text.py --build --surah 67 # one chapter
#   python3 quran_text.py --verify           # counts, basmala handling, provenance present
#
# Why a builder instead of reading the API at align time: the text is the reference the whole
# alignment rests on, so it has to be the same bytes every run and it has to say where it came
# from. One fetch, recorded, then read locally forever.
#
# Why the basmala is stripped: api.alquran.cloud prefixes the basmala to ayah 1 of every chapter
# except Al-Fatiha (where it is ayah 1) and At-Tawba (which has none). Left in place, the aligner
# is told that ayah 1 begins with four words the audio does not contain, and every word of that
# ayah is placed against the wrong stretch of sound. The builder removes it, records it on its own,
# and --verify proves the rule held for all 114.
#
# Output shape (what aaqib_boundaries.py, aaqib_accept.py and colab_align.py already read):
#   [{"ayah": 1, "surah": 67, "text": "..."}, ...]
import json, os, re, hashlib, sys, datetime, unicodedata

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
TXT = os.path.join(D, 'text')
API = 'https://api.alquran.cloud/v1/surah/%d/quran-uthmani'
BASMALA = 'بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ'
DIAC = re.compile('[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640\u06DD-\u06DF]')


def norm(s):
    return re.sub(r'\s+', ' ', DIAC.sub('', s)).strip()


def words_of(text):
    """The word list every consumer has to agree on. A token with no letter in it is a waqf mark
    (\u06d6-\u06ed), not a word: it is folded onto the word before it, exactly as build_surah.words
    does. Left as its own token it inflates the count the aligner is given and the builder is
    checked against, and the gate then refuses a good timings file for being 'words short'."""
    out = []
    for w in (text or '').split():
        if any(unicodedata.category(c) == 'Lo' for c in w):
            out.append(w)
        elif out:
            out[-1] += ' ' + w
    return out


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def build_one(n):
    raw_p = os.path.join(TXT, '%03d.json' % n)
    if not os.path.exists(raw_p):
        raise SystemExit('missing raw text for surah %d: %s' % (n, raw_p))
    raw = json.load(open(raw_p, encoding='utf-8'))
    data = raw['data']
    ayahs = data['ayahs']
    if len(ayahs) != data['numberOfAyahs']:
        raise SystemExit('surah %d: API says %d ayahs, carries %d' % (n, data['numberOfAyahs'], len(ayahs)))
    texts = [a['text'] for a in ayahs]
    basmala = None
    if n not in (1, 9):
        head = norm(' '.join(texts[0].split()[:4]))
        if head == norm(BASMALA):
            basmala = BASMALA
            texts[0] = ' '.join(texts[0].split()[4:])
        else:
            raise SystemExit('surah %d: ayah 1 does not open with the basmala (%r)' % (n, texts[0][:40]))
    rows = [{'ayah': i + 1, 'surah': n, 'text': t} for i, t in enumerate(texts)]
    out_p = os.path.join(TXT, '%03d_text.json' % n)
    json.dump(rows, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # The basmala is written beside the chapter, not into it, because the audio decides whether
    # it is there. Aaqib's chapter recordings open with it (112: sound from 1.00 to 6.73 s before
    # ayah 1 at 7.93 s), so an aligner given the chapter audio and a text without the basmala is
    # told the first words of ayah 1 are four words earlier than they are. Keeping it in its own
    # file lets the caller prepend it exactly when the audio carries it.
    bas_p = os.path.join(TXT, '%03d_basmala.json' % n)
    if basmala:
        json.dump({'surah': n, 'text': basmala, 'words': len(basmala.split())},
                  open(bas_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    elif os.path.exists(bas_p):
        os.remove(bas_p)
    return {
        'surah': n,
        'name': data.get('englishName'),
        'ayahs': len(rows),
        'words': sum(len([w for w in norm(r['text']).split()]) for r in rows),
        'basmala_stripped': bool(basmala),
        'basmala_file': (os.path.join(TXT, '%03d_basmala.json' % n) if basmala else None),
        'source_url': API % n,
        'source_sha256': sha(raw_p),
        'text_sha256': sha(out_p),
        'built_at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
    }


def build(only=None):
    ns = [only] if only else range(1, 115)
    man = {}
    man_p = os.path.join(TXT, 'manifest.json')
    if os.path.exists(man_p):
        man = json.load(open(man_p, encoding='utf-8'))
    for n in ns:
        m = build_one(n)
        man['%03d' % n] = m
        print('%03d  %3d ayahs  %5d words  basmala %s' % (n, m['ayahs'], m['words'],
                                                         'stripped' if m['basmala_stripped'] else 'n/a'))
    man['_source'] = 'api.alquran.cloud quran-uthmani (Tanzil Uthmani, Hafs)'
    man['_note'] = 'basmala is removed from ayah 1 and recorded; surah 1 keeps it as ayah 1, surah 9 has none'
    json.dump(man, open(man_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    print('manifest: %s' % man_p)


def raw_problem(k, entry):
    # The provenance is only worth having if it can be re-checked: the raw response is what the
    # built text came from, and a re-fetch that quietly changed under us would otherwise be
    # invisible. Absent raw is reported by the caller; a raw file that no longer hashes the same
    # is a real failure, because the manifest now describes a source we do not have.
    p = os.path.join(TXT, '%s.json' % k)
    if not os.path.exists(p):
        return 'raw'
    if entry.get('source_sha256') and sha(p) != entry['source_sha256']:
        return 'changed'
    return None


def verify():
    man_p = os.path.join(TXT, 'manifest.json')
    if not os.path.exists(man_p):
        raise SystemExit('no manifest: run --build first')
    man = json.load(open(man_p, encoding='utf-8'))
    bad, total, words, no_raw = [], 0, 0, []
    for n in range(1, 115):
        k = '%03d' % n
        p = os.path.join(TXT, '%s_text.json' % k)
        if k not in man:
            bad.append('%s: not in the manifest' % k)
            continue
        if not os.path.exists(p):
            bad.append('%s: manifest entry but no text file' % k)
            continue
        rows = json.load(open(p, encoding='utf-8'))
        if [r['ayah'] for r in rows] != list(range(1, len(rows) + 1)):
            bad.append('%s: ayah numbers are not 1..%d' % (k, len(rows)))
        if any(not r['text'].strip() for r in rows):
            bad.append('%s: an ayah has no text' % k)
        if man[k]['ayahs'] != len(rows):
            bad.append('%s: manifest says %d ayahs, file has %d' % (k, man[k]['ayahs'], len(rows)))
        if man[k]['text_sha256'] != sha(p):
            bad.append('%s: text changed since it was built' % k)
        rp = raw_problem(k, man[k])
        if rp == 'changed':
            bad.append('%s: the raw response no longer hashes what the manifest recorded' % k)
        elif rp == 'raw':
            no_raw.append(k)
        bp = os.path.join(TXT, '%s_basmala.json' % k)
        if man[k].get('basmala_file') and not os.path.exists(bp):
            bad.append('%s: basmala file recorded but missing' % k)
        if man[k].get('basmala_file'):
            b = json.load(open(bp, encoding='utf-8'))
            if len(b['text'].split()) != 4:
                bad.append('%s: basmala is %d words, expected 4' % (k, len(b['text'].split())))
        if n not in (1, 9) and not man[k]['basmala_stripped']:
            bad.append('%s: basmala not recorded as stripped' % k)
        if n == 9 and man[k]['basmala_stripped']:
            bad.append('%s: At-Tawba has no basmala but the manifest says one was stripped' % k)
        total += len(rows)
        words += sum(len(r['text'].split()) for r in rows)
    if total != 6236:
        bad.append('total ayahs %d, Hafs count is 6236' % total)
    print('%d chapters, %d ayahs, %d words' % (114, total, words))
    if no_raw:
        print('raw response not kept for %d chapters (provenance recorded, source not re-checkable)'
              % len(no_raw))
    if bad:
        for b in bad:
            print('BAD ' + b)
        raise SystemExit(1)
    print('all 114 chapters verified')


if __name__ == '__main__':
    if '--verify' in sys.argv:
        verify()
    else:
        build(int(opt('--surah')) if opt('--surah') else None)
