# Ayah boundaries for a chapter recording, from ASR words matched onto the Uthmani text.
#
#   python3 aaqib_boundaries.py --audio 67.mp3 --text 67_text.json --words 67_words_base.json
#
# The pause rule alone over-splits a long chapter (Al-Mulk: 47 spans for 30 ayahs), so the count
# and the content decide together here: the recognised words are aligned to the reference text,
# each ayah boundary falls between the last matched word of one ayah and the first of the next,
# and every boundary is then checked against the measured silence. A boundary that does not land
# in a pause is reported, not silently accepted.
import json, re, sys
import aaqib_align as A

DIAC = re.compile(r'[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640\u06DD-\u06DF]')


def norm(w):
    w = DIAC.sub('', w)
    w = re.sub(r'[أإآٱ]', 'ا', w)
    w = w.replace('ى', 'ي').replace('ة', 'ه').replace('ؤ', 'و').replace('ئ', 'ي').replace('ء', '')
    w = re.sub(r'[^\u0621-\u064A]', '', w)
    return w


def align(ref, hyp):
    """Needleman-Wunsch over words; returns a list of (ref_index, hyp_index) matches."""
    n, m = len(ref), len(hyp)
    if n * m > 4_000_000:
        raise SystemExit('too many words for the simple DP')
    S = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        S[i][0] = -i
    for j in range(1, m + 1):
        S[0][j] = -j
    for i in range(1, n + 1):
        ri = ref[i - 1]
        Si, Sp = S[i], S[i - 1]
        for j in range(1, m + 1):
            d = Sp[j - 1] + (2 if ri == hyp[j - 1] else -1)
            u = Sp[j] - 1
            l = Si[j - 1] - 1
            Si[j] = d if d >= u and d >= l else (u if u >= l else l)
    i, j, out = n, m, []
    while i > 0 and j > 0:
        if S[i][j] == S[i - 1][j - 1] + (2 if ref[i - 1] == hyp[j - 1] else -1):
            out.append((i - 1, j - 1)); i -= 1; j -= 1
        elif S[i][j] == S[i - 1][j] - 1:
            i -= 1
        else:
            j -= 1
    return list(reversed(out))


def main(argv):
    def opt(k, d=None):
        return argv[argv.index(k) + 1] if k in argv else d
    audio = opt('--audio', '67.mp3')
    text = json.load(open(opt('--text', '67_text.json'), encoding='utf-8'))
    words = json.load(open(opt('--words', '67_words_base.json'), encoding='utf-8'))

    ref, owner = [], []
    for a in text:
        for w in a['text'].split():
            nw = norm(w)
            if nw:
                ref.append(nw); owner.append(a['ayah'])
    hyp = [norm(w[0]) for w in words]
    pairs = align(ref, hyp)
    matched = {ri: hi for ri, hi in pairs}
    print('reference words %d, recognised %d, matched %d' % (len(ref), len(hyp), len(pairs)))

    # A word the recogniser missed leaves the boundary undetermined if we only look at matched
    # words: two joins on Al-Mulk collapsed onto one index that way. So interpolate a time for
    # every reference word between its matched neighbours, then read the boundary off the
    # reference text, which always knows where each ayah starts and ends.
    n_ref = len(ref)
    times = [None] * n_ref
    for ri, hi in pairs:
        times[ri] = (words[hi][1], words[hi][2])
    known = [i for i in range(n_ref) if times[i]]
    for i in range(n_ref):
        if times[i]:
            continue
        before = [k for k in known if k < i]
        after = [k for k in known if k > i]
        if before and after:
            b, a2 = before[-1], after[0]
            f = (i - b) / float(a2 - b)
            times[i] = (times[b][0] + f * (times[a2][0] - times[b][0]),
                        times[b][1] + f * (times[a2][1] - times[b][1]))
        elif before:
            times[i] = times[before[-1]]
        elif after:
            times[i] = times[after[0]]
    last, first = {}, {}
    for ri in range(n_ref):
        a = owner[ri]
        last[a] = ri
        first.setdefault(a, ri)
    pauses = []
    for s, e in A.runs(A.frames(audio)):
        pauses.append((s, e))
    gaps = [(pauses[i][1], pauses[i + 1][0]) for i in range(len(pauses) - 1)]

    bad = 0
    for a in sorted(last)[:-1]:
        if a not in last or (a + 1) not in first:
            print('  ayah %-3d no matched words on one side' % a); bad += 1; continue
        end_t = times[last[a]][1]
        next_t = times[first[a + 1]][0]
        mid = (end_t + next_t) / 2.0
        inside = [g for g in gaps if g[0] - 0.15 <= mid <= g[1] + 0.15]
        if inside:
            g = inside[0]
            print('  join %2d->%2d  last %6.2f  next %6.2f  mid %6.2f  pause %6.2f-%6.2f  OK'
                  % (a, a + 1, end_t, next_t, mid, g[0], g[1]))
        else:
            near = min(gaps, key=lambda g: min(abs(mid - g[0]), abs(mid - g[1])))
            d = min(abs(mid - near[0]), abs(mid - near[1]))
            print('  join %2d->%2d  last %6.2f  next %6.2f  mid %6.2f  nearest pause %6.2f-%6.2f  '
                  'OFF BY %.2fs' % (a, a + 1, end_t, next_t, mid, near[0], near[1], d))
            bad += 1
    print('%d join(s) outside a pause' % bad)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
