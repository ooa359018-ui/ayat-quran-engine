# Build one test video from a chapter-level Aaqib Azeez recording, in one command.
#
#   python3 aaqib_build.py --surah 112 --audio 112.mp3 --spans 112_spans.json [--tag aaqib112]
#                          [--ayahs 1-4] [--timings aaqib_112.json]
#
# switch_test.py does this for an everyayah reciter: it builds in <AYAT_DIR>/tests/<tag> so the
# certified queue is never touched. Aaqib has no everyayah directory, so this is the same shape
# with the audio coming from aaqib_prepare instead: cut the chapter at its ayah spans, write the
# per-ayah wavs and a segments file, then let the normal builder and renderer run unchanged.
import json, os, shutil, subprocess, sys

from quran_text import words_of

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
BASMALA = 'بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ'


def arg(name, default=None):
    a = sys.argv[1:]
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def die(msg):
    print('aaqib_build: ' + msg, file=sys.stderr)
    raise SystemExit(2)


S = int(arg('--surah') or 0)
AUDIO = arg('--audio') or ''
SPANS = arg('--spans') or ''
TIMINGS = arg('--timings') or ''
TAG = arg('--tag') or ('aaqib%d' % S)
if not S or not AUDIO:
    die('need --surah and --audio')
if not SPANS and not TIMINGS:
    die('need --spans (from aaqib_align/aaqib_boundaries) or --timings (quran-align shape)')

# Before anything is cut: a chapter whose licence cannot air does not get built. The guard is here
# rather than at upload because a finished file is an invitation to publish it.
import aaqib_audio
aaqib_audio.refuse_unless_publishable(S)

rng = (arg('--ayahs') or '1-').split('-')
A0 = int(rng[0] or 1)
A1 = int(rng[1]) if len(rng) > 1 and rng[1] else None

TREE = os.path.join(D, 'tests', TAG)
M = os.path.join(TREE, 'surah%d' % S)
os.makedirs(M, exist_ok=True)
for name, target in (('pool', os.path.join(D, 'pool')),
                     ('AmiriQuran.ttf', os.path.join(D, 'AmiriQuran.ttf')),
                     # The frame gate reads its approvals from AYAT_DIR, and this build runs with
                     # AYAT_DIR pointed at the test tree, so without this link every aaqib build
                     # waits forever for a look that has already been recorded.
                     ('frame_approvals.json', os.path.join(D, 'frame_approvals.json')),
                     ('deny.json', os.path.join(D, 'deny.json'))):
    link = os.path.join(TREE, name)
    if not os.path.exists(link) and os.path.exists(target):
        os.symlink(target, link)

# 1. Text. build_surah wants one entry per ayah, and it strips the basmala off ayah 1 itself, so
# the text here has to carry it for every surah that opens with one.
text_path = os.path.join(M, 't.json')
if not os.path.exists(text_path):
    import urllib.request
    url = 'https://api.quran.com/api/v4/quran/verses/uthmani?chapter_number=%d' % S
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'ayat-engine'}),
                                 timeout=30).read()
    verses = json.loads(raw)['verses']
    txt = {str(int(v['verse_key'].split(':')[1])): v['text_uthmani'] for v in verses}
    if S not in (1, 9) and '1' in txt and not txt['1'].startswith(BASMALA[:6]):
        txt['1'] = BASMALA + ' ' + txt['1']
    json.dump(txt, open(text_path, 'w', encoding='utf-8'), ensure_ascii=False)
    print('  text: %d ayah(s) from quran.com uthmani' % len(txt))
txt = json.load(open(text_path, encoding='utf-8'))
A1 = A1 or len(txt)

# 2. Gate. A timings file that has not passed the acceptance check is not rendered: a word that
# lights up 400 ms late is worse than a different reciter, so this refuses rather than warns. The
# text handed to the gate drops the basmala off ayah 1, exactly as build_surah's own words() does,
# or every count on ayah 1 would be four words out.
if TIMINGS:
    gate_text = os.path.join(M, 'gate_text.json')
    rows = []
    # A timings file whose first entry is the basmala as ayah 0 needs the gate's text to carry it
    # too, or check_shape refuses every ayah after it as "in the file but not in the text". The
    # words come from the basmala record the text cache already keeps, and the count is proved
    # against the timings before it is handed over.
    a0n = 0
    for r in json.load(open(TIMINGS, encoding='utf-8')):
        if int(r.get('ayah', 1)) == 0:
            a0n = len(r.get('segments') or []) or a0n
    if a0n:
        # The text cache is the source of the basmala, not the render tree: the tree holds only
        # what build_surah reads, and the basmala is deliberately kept out of the ayah text.
        bp = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'text',
                          '%03d_basmala.json' % S)
        if not os.path.exists(bp):
            die('the timings start with the basmala as ayah 0 but there is no %s' % bp)
        bw = words_of(json.load(open(bp, encoding='utf-8'))['text'])
        if len(bw) != a0n:
            die('the basmala text has %d words but the timings give it %d' % (len(bw), a0n))
        rows.append({'ayah': 0, 'text': ' '.join(bw)})
    for k in sorted(txt, key=int):
        ws = words_of(txt[k])
        if int(k) == 1:
            # Same rule build_surah uses: strip the basmala only when ayah 1 opens with it, or the
            # gate would count four words fewer than the builder renders and refuse a good file.
            head = [''.join(c for c in w if c.isalpha()) for w in ws[:4]]
            bare = [h.replace('ٱ', 'ا').replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
                    .replace('ى', 'ي').replace('ة', 'ه') for h in head]
            if bare == ['بسم', 'الله', 'الرحمن', 'الرحيم']:
                ws = ws[4:]
        rows.append({'ayah': int(k), 'text': ' '.join(ws)})
    json.dump(rows, open(gate_text, 'w', encoding='utf-8'), ensure_ascii=False)
    # The gate is the decider, so it runs on the inputs, not on a timer: when the timings, the
    # audio and the text it is handed are byte-identical to the run that passed, running it again
    # produces the same verdict and costs the whole render budget of a short build. A change to
    # any of the three re-runs it.
    import hashlib

    def _sha(path):
        h = hashlib.sha256()
        with open(path, 'rb') as fh:
            for blk in iter(lambda: fh.read(1 << 20), b''):
                h.update(blk)
        return h.hexdigest()

    marker = os.path.join(M, 'gate_pass.json')
    sig = {'timings': _sha(TIMINGS), 'audio': _sha(AUDIO), 'text': _sha(gate_text)}
    try:
        was = json.load(open(marker, encoding='utf-8'))
    except Exception:
        was = None
    if was == sig:
        print('  gate: cached PASS (timings, audio and text unchanged)')
        cmd = None
    else:
        cmd = [sys.executable, os.path.join(HERE, 'aaqib_accept.py'), '--timings', TIMINGS,
           '--audio', AUDIO, '--text', gate_text, '--surah', str(S)]
    asr = arg('--asr')
    if not asr and TIMINGS.endswith('.json'):
        side = TIMINGS[:-5] + '_asr.json'
        if os.path.exists(side):
            asr = side
    if asr and cmd:
        cmd += ['--asr', asr]
    if cmd:
        r = subprocess.run(cmd)
        if r.returncode:
            die('the timings file did not pass aaqib_accept.py, so nothing was cut or rendered')
        json.dump(sig, open(marker, 'w'))
        print('  gate: the timings file passed aaqib_accept.py')

# 2. Audio: the chapter cut into per-ayah files the builder can read.
cmd = [sys.executable, os.path.join(HERE, 'aaqib_prepare.py'), '--surah', str(S), '--audio', AUDIO,
       '--out', M]
WITH_BAS = '--basmala' in sys.argv
if WITH_BAS:
    cmd += ['--with-basmala']
if TIMINGS:
    cmd += ['--timings', TIMINGS]
    if arg('--offsets'):
        cmd += ['--offsets', arg('--offsets')]
else:
    cmd += ['--spans', SPANS]
# The cut is a minute and a half on a full chapter and it does not change between a build that
# died at the render and the build that retries it: skip it when every ayah file is already newer
# than the source audio. The basmala slice is part of the set, so a tree cut before it existed
# still gets cut again rather than rendering a chapter that opens at ayah 1.
_a0 = 0 if WITH_BAS else 1
_need = [f'{M}/{a:03d}.wav' for a in range(_a0, A1 + 1)]
if all(os.path.exists(x) and os.path.getmtime(x) > os.path.getmtime(AUDIO) for x in _need):
    print('  cut cached: %d ayah file(s) newer than the audio' % len(_need))
else:
    r = subprocess.run(cmd)
    if r.returncode:
        die('cutting the chapter failed')

# 3. Segments. Without word timings, one segment per ayah covering all its words: the builder then
# spreads the words across the ayah. That is the ayah-level look, and it is stated, not hidden.
align = os.path.join(TREE, 'aaqib_%d.json' % S)
if TIMINGS:
    shutil.copy2(TIMINGS, align)
else:
    import wave
    segs = []
    for a in range(1, A1 + 1):
        w = wave.open(os.path.join(M, '%03d.wav' % a))
        dur = w.getnframes() / float(w.getframerate())
        words = len(words_of(txt[str(a)])) - (4 if a == 1 else 0)
        segs.append({'surah': S, 'ayah': a, 'segments': [[0, max(words, 1), 0, int(dur * 1000)]],
                     'stats': {'insertions': 0, 'deletions': 0, 'transpositions': 0}})
    json.dump(segs, open(align, 'w'))
    print('  segments: ayah-level, %d ayah(s) (words spread inside each ayah)' % len(segs))

env = dict(os.environ, AYAT_DIR=TREE, AYAT_AUDIO_DIR='aaqib', AYAT_ALIGN=align,
           AYAT_SR='16000', AYAT_ASPECT=os.environ.get('AYAT_ASPECT', 'landscape'))
print('  tree: %s' % TREE)
def _prep_current():
    """Is the frame prep on disk still the prep for this chapter?

    build_surah has no memory of its own work: it re-renders every frame on every call, which is
    two to three minutes on a short and the entire budget of one tool call. A build that needs
    three calls therefore never reached the render at all. The prep is current when the timeline,
    the audio, the list, the last frame and the segments file are all newer than the source wavs.
    """
    P = os.path.join(M, 'test')
    need = [os.path.join(P, n) for n in ('tl.json', 'audio.wav', 'list.txt')]
    if not all(os.path.exists(x) for x in need):
        return False
    try:
        n = len(json.load(open(os.path.join(P, 'tl.json')))['tl'])
    except Exception:
        return False
    last = os.path.join(P, 's%04d.png' % (n - 1))
    if not os.path.exists(last):
        return False
    srcs = [os.path.join(M, '%03d.wav' % a) for a in range(0 if WITH_BAS else 1, A1 + 1)]
    newest = max([os.path.getmtime(x) for x in srcs if os.path.exists(x)] or [0])
    if os.path.getmtime(align) > newest:
        return False  # new timings: the words on screen have to be laid out again
    return all(os.path.getmtime(x) > newest for x in need + [last])


if _prep_current():
    print('  prep cached: frames, audio and timeline newer than the ayah wavs')
else:
    r = subprocess.run([sys.executable, os.path.join(HERE, 'build_surah.py'), str(S), str(A1), '1.0',
                        str(A0), str(A1), 'test']
                       + (['--no-basmala'] if '--no-basmala' in sys.argv else []), env=env)
    if r.returncode:
        die('prep failed')
r = subprocess.run([sys.executable, os.path.join(HERE, 'make_part.py'), str(S), str(A1), str(A0),
                    *( ['--basmala'] if WITH_BAS else ['--no-basmala'] ),
                    str(A1), 'test'], env=env)
if r.returncode:
    die('render failed')
out = os.path.join(M, 'test', 'small.mp4')
if not os.path.exists(out):
    die('render finished but there is no %s' % out)
print('VIDEO: %s' % out)
# The readability gate runs on what was actually built, never on the plan: a bright background
# behind white glyphs does not show up in a still nobody samples, and a frame that cannot be read
# is worse than a chapter that is late. This was a separate manual step until it was measured on a
# finished eight-minute build and nobody had run it.
rr = subprocess.run([sys.executable, os.path.join(HERE, 'check_readability.py'), out, '48'],
                    capture_output=True, text=True)
line = (rr.stdout or '').strip().splitlines()[-1] if (rr.stdout or '').strip() else ''
print('  readability: %s' % line)
if rr.returncode:
    die('the readability gate failed on %s: %s' % (out, line))
print('  a test tree; nothing in surah%d/ was touched' % S)
