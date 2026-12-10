# Long-surah part: python make_part.py SURAH NUM_AYAHS FIRST LAST TAG [N_CLIPS] [--small]
# Builds the v2-style video for an ayah range with fresh backgrounds.
# Default encode is the quality one (crf 20, 24 fps, 160k stereo) because YouTube takes any size
# through the chunked in-page upload. --small keeps the old ~190 kbps mono encode for a target
# that really has a size cap.
import datetime, os, sys, json, subprocess
argv = [a for a in sys.argv[1:] if not a.startswith('--')]
SMALL = '--small' in sys.argv
# The basmala is cut by aaqib_prepare and belongs to a chapter build; a part on the everyayah path
# has no slice for it and says so rather than letting the builder refuse in the middle of a render.
BAS = ['--basmala'] if '--basmala' in sys.argv else ['--no-basmala']
S, N, A0, A1, TAG = int(argv[0]), int(argv[1]), int(argv[2]), int(argv[3]), argv[4]
import excluded; excluded.guard(S, A0, A1, kind='part')  # refuse an excluded ayah before any work
# One clip, always: the background is a single shot for the whole video (FORMAT.md, owner
# Dec 8). The positional N_CLIPS is still accepted so older invocations run, and the count is
# what make_background will refuse if it is ever anything but 1.
NC = int(argv[5]) if len(argv) > 5 else int(os.environ.get('AYAT_NC') or 1)
D = os.environ.get('AYAT_DIR', '/downloads/ayat'); HERE = os.path.dirname(os.path.abspath(__file__))
M = f'{D}/surah{S}'; P = f'{M}/{TAG}'
# A full surah is 10-15 minutes of video: prep alone is minutes of frame and audio work, and a
# build that dies at the render stage used to start over from prep on the next attempt. Both the
# prep and the background are reused when they are newer than the source audio; delete the tag
# directory to force a rebuild. Same rule as make_short.py.
def _newest_source():
    srcs = [f'{M}/{i:03d}.wav' for i in range(A0, A1 + 1)]
    return max([os.path.getmtime(x) for x in srcs if os.path.exists(x)] or [0])


def _prep_ready():
    need = [f'{P}/tl.json', f'{P}/audio.wav', f'{P}/list.txt']
    if not all(os.path.exists(p) for p in need):
        return False
    newest = max(_newest_source(),
                 os.path.getmtime(os.path.join(HERE, 'build_surah.py')))
    # The prep is the text timeline, and build_surah.py is what writes it. Caching on the audio's
    # mtime alone meant a change to the text side never reached a build: the ayah number inside the
    # ornament was fixed in build_surah.py on Dec 6 and every long still drew an empty ring from a
    # timeline made on Dec 5. Anything cached by name carries the identity of what built it.
    return all(os.path.getmtime(p) > newest for p in need)


def _base_ready():
    b = f'{P}/base.mp4'
    return (os.path.exists(b) and os.path.getsize(b) > 0
            and os.path.getmtime(b) > os.path.getmtime(f'{P}/audio.wav')
            and os.path.exists(f'{P}/base_ids.json'))


if _prep_ready():
    print('prep cached, rendering only:', P, flush=True)
else:
    subprocess.run([sys.executable, f'{HERE}/build_surah.py', str(S), str(N), '0', str(A0), str(A1), TAG] + BAS, check=True)
T = json.load(open(f'{P}/tl.json'))['total']
sys.path.insert(0, HERE)
from backgrounds import make_background
# Which day this build is FOR. A part used to record nothing at all - no day, no build.json, no
# plan entry - so the day guard could not see a long the way it sees a short, and a part built for
# Friday looked like it had never been built anywhere (audit, Dec 10).
DAY = os.environ.get('AYAT_DAY') or datetime.date.today().isoformat()
import slot_guard
slot_guard.refuse(P, TAG, DAY, out_name='small.mp4')
json.dump({'surah': S, 'a0': A0, 'a1': A1, 'tag': TAG, 'day': DAY},
          open(f'{P}/build.json', 'w'), ensure_ascii=False)
_plan_dir = f'{D}/plan'
os.makedirs(_plan_dir, exist_ok=True)
_plan_path = f'{_plan_dir}/{DAY}.json'
try:
    _plan = json.load(open(_plan_path, encoding='utf-8'))
except (OSError, ValueError):
    _plan = {}
_plan[TAG] = M
json.dump(_plan, open(_plan_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
# The owner's no-repeat rule, checked in code before a frame is rendered (Dec 8): no ayah airs
# twice in a day, and a complete chapter is where a repeat would be most obvious. Rebuilding this
# same slot is not a clash, so its own tag is skipped.
import day_ranges
day_ranges.check_free(S, A0, A1, tag=TAG)
# A build opened by a recorded decision says so in its own build.json: the reason travels with the
# file, so nobody has to remember which build was allowed and why.
_repeat_ok = (os.environ.get('AYAT_REPEAT_OK') or '').strip()
if _repeat_ok:
    try:
        _b = json.load(open(f'{P}/build.json', encoding='utf-8'))
    except (OSError, ValueError):
        _b = {'surah': S, 'a0': A0, 'a1': A1, 'tag': TAG, 'day': DAY}
    _b['repeat_ok'] = _repeat_ok
    json.dump(_b, open(f'{P}/build.json', 'w', encoding='utf-8'), ensure_ascii=False)
from framecheck import gate as frame_gate
import render as R

# A finished build is finished. Without this, re-running the command on a surah that already
# has its master starts the render over at segment 0: on Dec 5 that happened to a 571 s
# Ar-Rahman master that was already correct and shipped. AYAT_FORCE=1 rebuilds anyway.
out = f'{P}/small.mp4'


def _right_shape(f):
    """The master must be the canvas this build was made for.

    A duration match alone keeps a file of the wrong shape, and the copy built from it carries
    that shape to the platform. It used to test "is it landscape", which was right while this was
    the long's only renderer; a short cut rendered from the same tree is portrait and would have
    been re-rendered on every run forever.
    """
    import geom
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height', '-of', 'csv=p=0', f], capture_output=True, text=True)
    return (r.stdout or '').strip() == '%d,%d' % (geom.CW, geom.CH)


def _finished(path, want):
    """Is that master really finished? A truncated file raises on probe, and a probe that raises
    must not stop the build: it means the file is not the finished article, so render it again."""
    try:
        return abs(R.duration(path) - want) <= 0.5 and _right_shape(path)
    except Exception:
        print('existing master is unreadable - rendering again', flush=True)
        return False


def _base_ids():
    try:
        return json.load(open(f'{P}/base_ids.json', encoding='utf-8')).get('ids') or []
    except (OSError, ValueError):
        return []


if (os.path.exists(out) and not os.environ.get('AYAT_FORCE') and _finished(out, T)):
    ids0 = _base_ids()
    # The shortcut used to be a name test. A clip can be denied after the master was rendered, and
    # the frame gate sits below this exit, so the denial never reached a finished build; the
    # readability gate was not re-run either. Both are re-judged here before "already rendered" is
    # printed, and a master that fails one is rebuilt instead of handed out (audit, Dec 10).
    _ok = True
    if ids0 and not str(ids0[0]).startswith('drift:'):
        try:
            frame_gate(ids0, P)
        except SystemExit:
            _ok = False
    if _ok:
        try:
            R.gate(out, samples=12)
        except RuntimeError:
            _ok = False
    if _ok:
        print('already rendered: %s (%.1f s of %.1f s) - set AYAT_FORCE=1 to rebuild'
              % (out, R.duration(out), T), flush=True)
        print(R.summary(out, T, ids0, 24))
        sys.exit(0)
    print('the finished master failed a gate - building it again', flush=True)
    for _f in (out, f'{P}/base.mp4'):
        try:
            os.remove(_f)
        except OSError:
            pass
_base_ok = False
if _base_ready():
    ids = json.load(open(f'{P}/base_ids.json'))['ids']
    # A cached base is judged before it is rendered from, not trusted because it is newer than the
    # audio. never_repeats and drifts_forward only ran inside backgrounds.make_background, so the
    # second render from a base nobody re-checked could ship a loop - that is how the Dec 10 long
    # went out, and a readability gate cannot see a 60-second loop.
    import backgrounds as _bgj
    try:
        verdict = _bgj.judge_base(f'{P}/base.mp4', ids)
    except Exception as exc:
        verdict = {'ok': False, 'why': 'the judge could not read the base: %s' % exc}
    if verdict.get('ok'):
        _base_ok = True
        print('background cached and judged:', f'{P}/base.mp4', ids, flush=True)
    else:
        print('cached background failed its own rule (%s) - cutting a fresh one'
              % verdict.get('why'), flush=True)
        for _f in (f'{P}/base.mp4', f'{P}/base_ids.json'):
            try:
                os.remove(_f)
            except OSError:
                pass
if _base_ok:
    pass
elif os.environ.get('AYAT_BG_FILE'):
    # A background built elsewhere and handed in: the still-drift used when nothing in the pool is
    # long enough to carry a whole long at a believable speed. It is not a pool pick, so there is no
    # clip to reserve and no palette gate to run; it carries its own proof from the builder
    # (backgrounds.drifts_forward), which is the only test that can judge a slow move.
    import shutil as _sh
    import geom as _g
    import backgrounds as _bgshape
    src = os.environ['AYAT_BG_FILE']
    _want = '%d,%d' % (_g.W, _g.H)
    _got = _bgshape.shape(src)
    if _got != _want:
        raise SystemExit(
            'refused: the supplied background is %s but the render draws it into the %s inset '
            '(geom.W x geom.H). A background built at the canvas size (%d,%d) cannot be '
            'alpha-merged with the mask: build it at the inset size.'
            % (_got or 'unreadable', _want, _g.CW, _g.CH))
    print('background supplied:', src, _got, flush=True)
    _sh.copy2(src, f'{P}/base.mp4')
    ids = ['drift:' + os.path.basename(src)]
    json.dump({'ids': ids, 'supplied': src}, open(f'{P}/base_ids.json', 'w'))
else:
    # Reserve and clear the gate BEFORE the background build. The gate used to run only after this
    # build returned, so a build killed by a timeout left a pick on disk that nothing had looked
    # at, and the next run rendered from the cached base as if it had passed. The look is now a
    # precondition of the build, not a step after it.
    import backgrounds as _bg
    ids = _bg.reserve(f'{TAG}-{S}-{A0}-{A1}', NC)
    json.dump({'ids': ids}, open(f'{P}/base_ids.json', 'w'))
    frame_gate(ids, P)
    ids = make_background(f'{P}/base.mp4', T + 2, f'{TAG}-{S}-{A0}-{A1}', n_clips=NC, clips=ids)
    json.dump({'ids': ids}, open(f'{P}/base_ids.json', 'w'))
# The frame gate runs on the pick before a word is drawn on it: a palette tripwire in code, and a
# human look recorded per clip. Three clips were denied on Dec 6 after they had already been
# rendered into a cut, which is why the pick is now a stopping point and not a formality.
frame_gate(ids, P) if not str(ids[0]).startswith('drift:') else None
out = f'{P}/small.mp4'
# Same resumable chain as the shorts: a 13-minute surah never fits one call, and a killed render
# leaves a file that plays and is short. Run the command again to continue where it stopped.
budget = float(os.environ['AYAT_RENDER_BUDGET']) if os.environ.get('AYAT_RENDER_BUDGET') else None
seg = float(os.environ.get('AYAT_SEG', '90'))
# A short cut rendered from the same tree has to fit a platform cap, so the video bitrate comes
# from the budget rather than from a quality setting. When no cap is asked for, the encode stays
# quality-driven exactly as before.
VIDEO_BR = os.environ.get('AYAT_VIDEO_BITRATE') or ('190k' if SMALL else None)
AUDIO_BR = os.environ.get('AYAT_AUDIO_BITRATE') or ('64k' if SMALL else '160k')
VERT = os.environ.get('AYAT_ASPECT', '').strip().lower() in ('vertical', '9:16', 'short', 'shorts', 'v')
fps = int(os.environ.get('AYAT_FPS') or (30 if VERT else 24))
_kw = dict(seg=seg, fps=fps, audio_bitrate=AUDIO_BR, channels=1 if SMALL else 2, budget=budget)
if VIDEO_BR:
    _kw['bitrate'] = VIDEO_BR
else:
    _kw['crf'] = 22 if SMALL else 20
res = R.render_split(P, out, T, **_kw)
if res is None:
    print('render not finished: run the same command again to continue', flush=True)
    sys.exit(3)
R.verify(out, T)
R.gate(out, samples=30)
print(R.summary(out, T, ids, fps))
print(out, round(T, 1), 's', os.path.getsize(out), 'bytes', ids, flush=True)
