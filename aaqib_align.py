# Ayah-level timing for a chapter-level recitation, from the audio alone.
#
#   python3 aaqib_align.py --audio 112.mp3 --surah 112 [--asr]
#
# Why: Aaqib Azeez's CC0 recordings are one MP3 per chapter, and every word-level timing corpus
# we can consume is built from a different, non-permissive recitation. Before any aligner is
# involved, the audio itself says where the ayahs are: his murattal stops about 1.2 s at every
# ayah join, and only breathes briefly inside one. So the spans come from the energy envelope,
# and the count is checked against the surah's ayah count. Nothing here needs a model.
import json, subprocess, sys, os

SR = 16000
WIN = 400          # 25 ms frames
THR = 0.02         # RMS gate: speech above, silence below
BRIDGE = 0.12      # join runs separated by a shorter gap (consonant closure, not a pause)
AYAH_GAP = 0.60    # a pause at least this long separates ayahs
MIN_SPAN = 0.15

AYAH_COUNT = {112: 4, 113: 5, 114: 6, 111: 5, 110: 3, 109: 6, 108: 3, 107: 7, 106: 4, 105: 5,
              104: 9, 103: 3, 102: 8, 101: 11, 100: 11, 99: 8, 98: 8, 97: 5, 96: 19, 95: 8}


def frames(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-f', 's16le', '-'], capture_output=True).stdout
    import array
    a = array.array('h')
    a.frombytes(raw)
    out = []
    for i in range(0, len(a) - WIN, WIN):
        chunk = a[i:i + WIN]
        out.append((sum(x * x for x in chunk) / len(chunk)) ** 0.5 / 32768.0)
    return out


def runs(rms, thr=THR):
    t = lambda i: i * WIN / SR
    out, i = [], 0
    while i < len(rms):
        if rms[i] > thr:
            j = i
            while j < len(rms) and rms[j] > thr:
                j += 1
            out.append([t(i), t(min(j, len(rms)))])
            i = j
        else:
            i += 1
    merged = []
    for s, e in out:
        if merged and s - merged[-1][1] < BRIDGE:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    return [r for r in merged if r[1] - r[0] >= MIN_SPAN]


def spans(path, gap=AYAH_GAP):
    """Merge speech runs into ayah spans: a gap shorter than `gap` is inside an ayah."""
    rs = runs(frames(path))
    out = []
    for s, e in rs:
        if out and s - out[-1][1] < gap:
            out[-1][1] = e
        else:
            out.append([s, e])
    return out


def main(argv):
    audio = argv[argv.index('--audio') + 1] if '--audio' in argv else '112.mp3'
    surah = int(argv[argv.index('--surah') + 1]) if '--surah' in argv else 112
    sp = spans(audio)
    want = AYAH_COUNT.get(surah)
    print('%s: %d span(s), surah %d has %s ayah(s)' % (audio, len(sp), surah, want))
    # The basmala opens most chapters and is not an ayah of them: it shows up as a leading span.
    basmala = None
    if want and len(sp) == want + 1:
        basmala = sp.pop(0)
        print('  basmala  %6.2f-%6.2f' % tuple(basmala))
    for i, (s, e) in enumerate(sp, 1):
        print('  ayah %-3d %6.2f-%6.2f  %.2fs' % (i, s, e, e - s))
    if want and len(sp) != want:
        print('  WARNING: %d spans against %d ayahs - the pause rule did not separate them'
              % (len(sp), want))
    if '--out' in argv:
        json.dump({'surah': surah, 'basmala': basmala,
                   'ayahs': [{'ayah': i, 'start': round(s, 3), 'end': round(e, 3)}
                             for i, (s, e) in enumerate(sp, 1)]},
                  open(argv[argv.index('--out') + 1], 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
