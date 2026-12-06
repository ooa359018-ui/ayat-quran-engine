# One long chapter, two artifacts.
#
#   python3 make_cut.py --surah 67 --src full67 --tag cut67
#
# The long slot used to choose between two bad options: fit the whole surah inside the short-form
# size cap, which turns a 36-minute chapter into a near-still, or break the cap and lose the
# short-form copy that day. Neither is needed. The chapter build already holds everything both
# files need - the per-ayah audio, the word timeline, the rendered segments - so this renders a
# second, short artifact from the same tree.
#
# What it will not do:
#   - touch the YouTube artifact. It only reads the chapter tree; the cut gets its own tag
#     directory, its own footage and its own file name.
#   - trim a video to fit a number. The range is whole ayahs from ayah 1, and the bitrate is what
#     the cap allows at the length those ayahs come to.
#   - open a chapter without its basmala. Starting at ayah 1 is what makes the builder's refusal
#     apply here unchanged.
import json, os, subprocess, sys, wave

from cut_plan import plan_cut  # the range and bitrate choice, tested in selftest

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
# The build inserts no silence between ayahs: make_part concatenates the ayah audio as it is.
# A planning gap of 1.0 made the plan believe 28 ayahs filled 210 s when they filled 168 s, so
# every cut came out about 34 s short of its target and gave up four ayahs. The number the plan
# uses has to be the number the build produces, so this is 0 and the dry run is the proof.
GAP = 0.0


def arg(name, default=None):
    a = sys.argv[1:]
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def die(msg):
    print('make_cut: ' + msg, file=sys.stderr)
    raise SystemExit(2)


def wav_seconds(p):
    with wave.open(p) as w:
        return w.getnframes() / float(w.getframerate())


S = int(arg('--surah') or 0)
SRC = arg('--src') or ''
TAG = arg('--tag') or ('cut%d' % S)
TARGET = float(arg('--target') or 210.0)
MAX_MB = float(arg('--max-mb') or 25.0)
AUDIO_BPS = int(arg('--audio-bps') or 96000)
MIN_VIDEO = int(arg('--min-video-bps') or 600000)
MAX_VIDEO = int(arg('--max-video-bps') or 3000000)
NC = arg('--clips') or '3'
# Two routes. The default reads an aaqib chapter tree (the new recitation, word timings per
# chapter). --basit reads the live surah tree the noon long is already built from, so the cut
# is available on the rotation that ships today - the long on that route can exceed the cap
# too, and the cut is what gives it a short-form copy without shrinking the long.
BASIT = '--basit' in sys.argv
DRY = '--dry-run' in sys.argv
AUDIO = arg('--audio') or os.path.join(D, 'aaqib', '%03d.mp3' % S)
TIMINGS = arg('--timings') or os.path.join(D, 'aaqib', 'timings', '%03d.json' % S)
if not S or not SRC:
    die('need --surah and --src (a tag under tests/, or a path to a chapter tree)')

if BASIT and SRC in ('.', '', 'live'):
    SRC_TREE = os.path.join(D, 'surah%d' % S)   # the tree the noon long is built from
else:
    SRC_TREE = SRC if os.path.isdir(SRC) else os.path.join(D, 'tests', SRC)
SM = os.path.join(SRC_TREE, 'surah%d' % S)
if not os.path.isdir(SM):
    SM = SRC_TREE
if not os.path.exists(os.path.join(SM, 't.json')):
    die('no t.json in %s: that is not a chapter tree' % SM)
if not BASIT:
    for p, what in ((AUDIO, 'chapter audio'), (TIMINGS, 'timings file')):
        if not os.path.exists(p):
            die('missing %s: %s' % (what, p))

# The range and the bitrate come from cut_plan, which is the same arithmetic this script used to
# carry inline: it was moved out so it can be tested without a chapter tree or a render, and a second
# copy here would be the copy that drifts.
spans = {}
bas = os.path.join(SM, '000.wav')
if os.path.exists(bas):
    spans[0] = wav_seconds(bas)
a = 1
while os.path.exists(os.path.join(SM, '%03d.wav' % a)):
    spans[a] = wav_seconds(os.path.join(SM, '%03d.wav' % a))
    a += 1
if not spans:
    die('no ayah audio in %s' % SM)
NAYAHS = len(json.load(open(os.path.join(SM, 't.json'), encoding='utf-8')))
A1, video_bps, dur, limit = plan_cut(spans, cap_mb=MAX_MB, audio_bps=AUDIO_BPS,
                                     min_video_bps=MIN_VIDEO, max_video_bps=MAX_VIDEO,
                                     target_s=TARGET, gap=GAP)
print('cut: ayahs 1-%d of %d, about %.0f s (limit %.0f s), video %d bps, audio %d bps, cap %g MB, '
      'route %s' % (A1, NAYAHS, dur, limit, video_bps, AUDIO_BPS, MAX_MB,
                    'basit' if BASIT else 'aaqib'), flush=True)
if DRY:
    print('dry run: plan only, nothing rendered')
    raise SystemExit(0)

env = dict(os.environ, AYAT_ASPECT='vertical', AYAT_AUDIO_BITRATE='%dk' % (AUDIO_BPS // 1000),
           AYAT_VIDEO_BITRATE='%dk' % (video_bps // 1000), AYAT_NC=NC,
           AYAT_LEAD='0.15', AYAT_SEG='45')
if BASIT:
    # make_part renders straight from {AYAT_DIR}/surahN, which is the tree the noon long is built
    # from, so the cut speaks the same recitation as the long by construction.
    cmd = [sys.executable, os.path.join(HERE, 'make_part.py'), str(S), str(NAYAHS), '1', str(A1),
           TAG, str(NC), '--no-basmala']
    print('  ' + ' '.join(cmd[1:]), flush=True)
    r = subprocess.run(cmd, env=env)
    if r.returncode in (3, 4):
        # The frame gate stopped the build after the pick. 3 is a refusal (a denied or palette-breaking
        # clip), 4 is a wait (the pick needs a human look). Neither is a failed render, and saying so
        # matters: the pick is cached, so the next run resumes instead of picking again.
        print('the frame gate stopped the cut before the render: %s'
              % ('refused' if r.returncode == 3 else 'waiting for a look at the pick'), flush=True)
        raise SystemExit(r.returncode)
    if r.returncode:
        die('the cut build failed')
    cut = os.path.join(D, 'surah%d' % S, TAG, 'small.mp4')
    long_ = os.path.join(D, 'surah%d' % S, 'full', 'upload.mp4')
else:
    # Same text, so the cut cannot say a different verse from the long: copied in, not re-fetched.
    TREE = os.path.join(D, 'tests', TAG)
    CM = os.path.join(TREE, 'surah%d' % S)
    os.makedirs(CM, exist_ok=True)
    if not os.path.exists(os.path.join(CM, 't.json')):
        with open(os.path.join(SM, 't.json'), encoding='utf-8') as f:
            open(os.path.join(CM, 't.json'), 'w', encoding='utf-8').write(f.read())
    cmd = [sys.executable, os.path.join(HERE, 'aaqib_build.py'), '--surah', str(S),
           '--audio', AUDIO, '--timings', TIMINGS, '--ayahs', '1-%d' % A1, '--tag', TAG, '--basmala']
    print('  ' + ' '.join(cmd[1:]), flush=True)
    r = subprocess.run(cmd, env=env)
    if r.returncode:
        die('the cut build failed')
    cut = os.path.join(CM, 'test', 'small.mp4')
    long_ = os.path.join(SM, 'test', 'small.mp4')

if os.path.abspath(cut) == os.path.abspath(long_):
    die('the cut would overwrite the long: %s' % cut)
if not os.path.exists(cut):
    die('the build finished but there is no %s' % cut)


def measure(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'format=duration,size,bit_rate', '-show_entries',
                        'stream=codec_type,bit_rate,width,height',
                        '-of', 'json', path], capture_output=True, text=True)
    d = json.loads(r.stdout or '{}')
    fmt = d.get('format') or {}
    v = next((x for x in d.get('streams') or [] if x.get('codec_type') == 'video'), {})
    a = next((x for x in d.get('streams') or [] if x.get('codec_type') == 'audio'), {})
    return {'dur': float(fmt.get('duration') or 0), 'bytes': int(fmt.get('size') or 0),
            'total': int(fmt.get('bit_rate') or 0), 'video': int(v.get('bit_rate') or 0),
            'audio': int(a.get('bit_rate') or 0),
            'shape': '%sx%s' % (v.get('width'), v.get('height'))}


def lufs(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-af',
                        'ebur128=framelog=quiet', '-f', 'null', '-'],
                       capture_output=True, text=True)
    for line in ((r.stderr or '') + (r.stdout or '')).splitlines():
        line = line.strip()
        if line.startswith('I:') and 'LUFS' in line:
            return line.split()[1]
    return '?'


rows = []
for label, path in (('long', long_), ('cut', cut)):
    if not os.path.exists(path):
        rows.append((label, None))
        continue
    m = measure(path)
    m['lufs'] = lufs(path)
    rows.append((label, m))
print('')
print('%-5s %8s %9s %9s %9s %9s %10s %7s' %
      ('file', 'seconds', 'MB', 'total bps', 'video bps', 'audio bps', 'shape', 'LUFS'))
for label, m in rows:
    if m is None:
        print('%-5s  (not built yet)' % label)
        continue
    print('%-5s %8.2f %9.2f %9d %9d %9d %10s %7s' %
          (label, m['dur'], m['bytes'] / 1048576.0, m['total'], m['video'], m['audio'],
           m['shape'], m['lufs']))
cm = dict(rows).get('cut')
if cm:
    if cm['bytes'] > MAX_MB * 1024 * 1024:
        die('the cut is %.2f MB, over the %g MB cap' % (cm['bytes'] / 1048576.0, MAX_MB))
    if cm['audio'] < 64000:
        die('the cut audio is %d bps, under the 64k floor' % cm['audio'])
    print('cut fits: %.2f MB of %g MB, audio %d bps (floor 64000)'
          % (cm['bytes'] / 1048576.0, MAX_MB, cm['audio']))
print('CUT: %s' % cut)
