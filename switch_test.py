# Build ONE test video with a different recitation, without touching the certified queue.
#
#   python3 switch_test.py --surah 55 --ayahs 1-20 --audio-dir Alafasy_128kbps \
#                          --align /downloads/ayat/segments/Alafasy_128kbps.json --tag audiotest
#
# Main, Dec 6: the recitation is moving to licensed audio, and the switch has to be provable on one
# video before it goes anywhere near the queue. So this builds into its own tree
# (<AYAT_DIR>/tests/<tag>), symlinks the clip pool so the look is identical, and never writes into
# surah<S>/ where the certified files live. The one failure a render cannot show is a segments file
# recorded against a different voice - the words would drift and the video would still look fine -
# so the ayah range is checked against the segments file before anything is rendered.
import json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('AYAT_DIR', '/downloads/ayat')


def arg(name, default=None):
    a = sys.argv[1:]
    if name in a and a.index(name) + 1 < len(a):
        return a[a.index(name) + 1]
    return default


def die(msg):
    print('switch_test: ' + msg, file=sys.stderr)
    raise SystemExit(2)


S = int(arg('--surah') or 0)
rng = (arg('--ayahs') or '1-').split('-')
A0 = int(rng[0] or 1)
A1 = int(rng[1]) if len(rng) > 1 and rng[1] else None
AUDIO = arg('--audio-dir') or ''
ALIGN = arg('--align') or ''
TAG = arg('--tag') or 'audiotest'
if not S or not AUDIO or not ALIGN:
    die('need --surah, --audio-dir and --align')

if not os.path.exists(ALIGN):
    die('no segments file at %s' % ALIGN)
try:
    seg = json.load(open(ALIGN, encoding='utf-8'))
except Exception as e:
    die('segments file does not parse as JSON: %s' % e)
have = {r.get('ayah') for r in seg if r.get('surah') == S}
if not have:
    die('the segments file has no ayahs for surah %d - it is the wrong file or the wrong surah' % S)
A1 = A1 or max(have)
missing = [a for a in range(A0, A1 + 1) if a not in have]
if missing:
    die('the segments file has no timings for ayahs %s of surah %d' % (missing[:8], S))

TREE = os.path.join(D, 'tests', TAG)
M = os.path.join(TREE, 'surah%d' % S)
os.makedirs(M, exist_ok=True)
# The pool and the font come from the real tree so the look is identical; nothing is copied that a
# build could modify in place.
for name, target in (('pool', os.path.join(D, 'pool')), ('AmiriQuran.ttf', os.path.join(D, 'AmiriQuran.ttf'))):
    link = os.path.join(TREE, name)
    if not os.path.exists(link) and os.path.exists(target):
        os.symlink(target, link)
align_local = os.path.join(TREE, os.path.basename(ALIGN))
if not os.path.exists(align_local):
    shutil.copy2(ALIGN, align_local)

env = dict(os.environ, AYAT_DIR=TREE, AYAT_AUDIO_DIR=AUDIO, AYAT_ALIGN=align_local)
print('switch_test: surah %d ayahs %d-%d, audio %s, segments %s' % (S, A0, A1, AUDIO, os.path.basename(ALIGN)))
print('  tree: %s' % TREE)

r = subprocess.run([sys.executable, os.path.join(HERE, 'fetch_surah.py'), str(S), str(A1)], env=env)
if r.returncode:
    die('fetch failed for %s (does that reciter exist on everyayah?)' % AUDIO)
r = subprocess.run([sys.executable, os.path.join(HERE, 'build_surah.py'), str(S), str(A1), '1.0',
                    str(A0), str(A1), 'test', '--no-basmala'], env=env)
if r.returncode:
    die('prep failed, see the build_surah output above')
r = subprocess.run([sys.executable, os.path.join(HERE, 'make_part.py'), str(S), str(A1), str(A0), str(A1),
                    'test', '3'], env=env)
if r.returncode:
    die('render failed, see the make_part output above')
src = os.path.join(M, 'test', 'small.mp4')
if not os.path.exists(src):
    die('the render finished but there is no %s' % src)
print('TEST VIDEO: %s' % src)
print('  this is a test, not queue material: nothing in surah%d/ was touched' % S)
