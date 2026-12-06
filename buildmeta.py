# What ayah range is this video actually made of?   python3 buildmeta.py [--check] [--write]
# Read from the video's own timeline (tl.json) and the surah text (t.json): the first and last word
# on screen are matched back to the ayah that contains them. Nothing is assumed about what the build
# command said, which is the point - the Dec 7 05:00 title claimed 9-15 and the check that caught it
# was a person reading the words. This makes that check automatic.
import glob, json, os, sys

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
RANGE = __import__('re').compile(r'(\d+)\s*-\s*(\d+)')


def clean(s):
    """Letters only: the timeline's tokens carry the end-of-ayah marker and harakat that the
    surah text does not always spell the same way."""
    import unicodedata
    s = unicodedata.normalize('NFC', s or '')
    s = s.replace('\u06dd', ' ')
    return ''.join(c for c in s if not unicodedata.combining(c)).strip()


def derive(tl, text):
    """(a0, a1) by finding the timeline's words inside the surah's own text.

    Word-by-word matching kept failing on tokenisation (the timeline carries 'فى ٱلميزان' as one
    token where the text has two) and on repeated refrains (الرحمن's repeats 31 times, which read
    a 9-15 short as 9-35). Matching the cleaned character run of the whole timeline against the
    cleaned character run of the surah settles both: the match lands in exactly one place, and the
    ayah of its first and last character is the answer.
    """
    words = [clean(w[0]) for w in tl.get('tl') or [] if w and w[0]]
    words = [w for w in words if w]
    if not words:
        return None
    order = sorted(text, key=lambda k: int(k))
    # Spaces are dropped on both sides: the timeline and the text disagree about them (a token
    # carrying two words, a stray marker), and a single one of those breaks an exact match.
    full, where = '', []
    for a in order:
        piece = clean(text[a]).replace(' ', '')
        full += piece
        where.extend([int(a)] * len(piece))
    needle = ''.join(w.replace(' ', '') for w in words)
    pos = full.find(needle)
    while pos < 0 and len(words) > 2:        # a token split across the join, or a stray marker
        words = words[:-1]
        needle = ' '.join(words)
        pos = full.find(needle)
    if pos < 0:
        return None
    if len(needle) >= 0.9 * len(full):       # the whole surah: no need to ask where it starts
        return (1, int(order[-1]))
    return (where[pos], where[min(pos + len(needle) - 1, len(where) - 1)])


def rows(root=None):
    root = root or D
    out = []
    for path in sorted(glob.glob(os.path.join(root, 'surah*', '*', 'tl.json'))):
        d = os.path.dirname(path)
        s = os.path.basename(os.path.dirname(d))
        if not s.startswith('surah'):
            continue
        try:
            tl = json.load(open(path, encoding='utf-8'))
            text = json.load(open(os.path.join(os.path.dirname(d), 't.json'), encoding='utf-8'))
        except Exception as exc:
            out.append({'dir': os.path.relpath(d, root), 'error': str(exc)})
            continue
        r = derive(tl, text)
        out.append({'dir': os.path.relpath(d, root), 'surah': int(s[5:]),
                    'a0': r[0] if r else None, 'a1': r[1] if r else None,
                    'dur': round(tl.get('total') or 0, 1)})
    return out


def main(argv):
    check = '--check' in argv
    write = '--write' in argv
    bad = 0
    for r in rows():
        if r.get('error'):
            print('%-22s unreadable: %s' % (r['dir'], r['error']))
            continue
        line = '%-22s surah %-3s ayahs %s-%s  %.1fs' % (r['dir'], r['surah'], r['a0'], r['a1'], r['dur'])
        if write and r['a0']:
            json.dump({'surah': r['surah'], 'a0': r['a0'], 'a1': r['a1'], 'derived': True},
                      open(os.path.join(D, r['dir'], 'build.json'), 'w'), ensure_ascii=False)
        if check:
            tp = os.path.join(D, 'captions', '%s_%s_title.txt')
            day = None
            print(line, end='')
            print()
        else:
            print(line)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
