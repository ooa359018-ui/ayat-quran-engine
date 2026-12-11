# One-command short (v2 style, fresh real-footage background):
#   python make_short.py SURAH NUM_AYAHS FIRST LAST TAG
# e.g. python make_short.py 93 11 1 5 s1  ->  /downloads/ayat/surah93/s1/short_s1.mp4
# Steps: fetch Abdul Basit ayah audio + text if missing, build frames/audio with build_surah.py,
# make a fresh never-used background (backgrounds.py), render through render.py, then gate the
# result (duration matches the audio, white text readable) before printing the path.
import os, shutil, sys, json, subprocess, time, urllib.request, datetime
os.environ.setdefault('AYAT_ASPECT', 'vertical')  # shorts are 1080x1920
S, N, A0, A1, TAG = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
import excluded; excluded.guard(S, A0, A1, kind='short')  # refuse an excluded ayah before any work
D = os.environ.get('AYAT_DIR', '/downloads/ayat'); HERE = os.path.dirname(os.path.abspath(__file__))
M = f'{D}/surah{S}'; os.makedirs(M, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0'}
def get(url, path, tries=4):
    # A transient CDN hiccup used to abort a whole build halfway through the ayah loop, leaving a
    # half-filled surah folder that the next run then trusted. Retry with backoff and write to a
    # temp name, so a partial download can never be mistaken for a finished one.
    last = None
    for i in range(tries):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
            if not data:
                raise IOError('empty body')
            tmp = path + '.part'
            open(tmp, 'wb').write(data)
            os.replace(tmp, path)
            return
        except Exception as e:
            last = e
            time.sleep(3 + 5 * i)
    raise IOError('download failed after %d tries: %s (%s)' % (tries, url, last))
if not os.path.exists(f'{M}/t.json'):
    d = json.load(urllib.request.urlopen(urllib.request.Request(
        f'https://api.alquran.cloud/v1/surah/{S}/quran-uthmani', headers=UA), timeout=60))['data']['ayahs']
    json.dump({str(x['numberInSurah']): x['text'] for x in d}, open(f'{M}/t.json', 'w'), ensure_ascii=False)
# Audio quality: the 64 kbps source was the quiet weak point of every video (22 kHz, mono-ish).
# The 192 kbps Murattal set is the same recording at 44.1 kHz, so new videos take that and keep the
# rate all the way to the encoder. Word timing comes from the ms index, so it is unaffected.
SRC_DIR = os.environ.get('AYAT_AUDIO_DIR', 'Abdul_Basit_Murattal_192kbps')
SR = int(os.environ.get('AYAT_SR', '44100'))
os.environ['AYAT_SR'] = str(SR)
import wave


def wav_rate(path):
    try:
        with wave.open(path) as wv:
            return wv.getframerate()
    except Exception:
        return 0


for a in range(A0, A1 + 1):
    w = f'{M}/{a:03d}.wav'
    if wav_rate(w) != SR:
        mp3 = f'{M}/{a:03d}.mp3'
        if not os.path.exists(mp3) or os.path.getsize(mp3) < 2000:
            get(f'https://everyayah.com/data/{SRC_DIR}/{S:03d}{a:03d}.mp3', mp3)
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', mp3, '-ac', '1', '-ar', str(SR),
                        '-f', 'wav', w], check=True)
# Standing surah label at the top of every short (owner's call, Dec 5 via Main: shorts only, the
# long videos get their identity from the thumbnail and title). The name comes from the same API
# the text does and is cached per surah, so a fetch failure cannot silently drop the label.
nf = f'{M}/name.txt'
if not os.path.exists(nf):
    try:
        meta = json.load(urllib.request.urlopen(urllib.request.Request(
            f'https://api.alquran.cloud/v1/surah/{S}', headers=UA), timeout=60))['data']
        open(nf, 'w', encoding='utf-8').write(meta.get('name') or f'سورة {S}')
    except Exception as e:
        print('label fetch failed, using number:', e)
        open(nf, 'w', encoding='utf-8').write(f'سورة {S}')
os.environ['AYAT_LABEL'] = open(nf, encoding='utf-8').read().strip()
P = f'{M}/{TAG}'
# build_surah.py spends most of a short's build time on frames and audio that do not change between
# runs. On Dec 5 that meant every retry burned the whole window on prep and the render never ran, so
# an interrupted short could never be finished. Reuse the prep when it is newer than the source
# audio; delete the tag directory to force a rebuild.
def _prep_ready():
    need = [f'{P}/tl.json', f'{P}/audio.wav', f'{P}/list.txt']
    if not all(os.path.exists(p) for p in need):
        return False
    # The prep on disk belongs to a RANGE, not just to a tag. Reusing it for a different range
    # would lay the old ayahs' frames and audio under the new caption, and the duration check
    # cannot see it: build.json says which ayahs the prep was made from.
    try:
        was = json.load(open(f'{P}/build.json', encoding='utf-8'))
        if (was.get('surah'), was.get('a0'), was.get('a1')) != (S, A0, A1):
            print('prep is for ayahs %s-%s, this build is %s-%s: rebuilding prep'
                  % (was.get('a0'), was.get('a1'), A0, A1), flush=True)
            return False
    except (OSError, ValueError):
        pass
    srcs = [f'{M}/{i:03d}.wav' for i in range(A0, A1 + 1)]
    newest_src = max([os.path.getmtime(s) for s in srcs if os.path.exists(s)] or [0]
                     + [os.path.getmtime(os.path.join(HERE, 'build_surah.py'))])
    return all(os.path.getmtime(p) > newest_src for p in need)


if _prep_ready():
    print('prep cached, rendering only:', P)
else:
    # A short opens on its ayat: the everyayah source has no basmala slice, and a chapter build
    # on the aaqib path is where the basmala belongs.
    subprocess.run([sys.executable, f'{HERE}/build_surah.py', str(S), str(N), '0', str(A0), str(A1), TAG,
                    '--no-basmala'], check=True)
# Which day this build is FOR. A slot folder is keyed by surah and tag, not by date, so two days
# that use the same surah share one folder: on Dec 10 the Friday Al-Waqi'ah shorts were written
# over tonight's READY files in surah56/s4 and s5, and only a hand-restore put them back. Recording
# the day in build.json is what lets the guard below tell "my own rebuild" from "another day's
# video".
DAY = os.environ.get('AYAT_DAY') or datetime.date.today().isoformat()
try:
    _was = json.load(open(f'{P}/build.json', encoding='utf-8'))
except (OSError, ValueError):
    _was = {}
import slot_guard
slot_guard.refuse(P, TAG, DAY)
T = json.load(open(f'{P}/tl.json'))['total']
sys.path.insert(0, HERE)
# What this short was built for, beside the file. slot.py checks the caption's ayah range against
# it, so a title written for a different range (the Dec 7 05:00 title read 9-15 for a 5-8 video)
# fails certification instead of going out with the wrong ayat in the name.
json.dump({'surah': S, 'a0': A0, 'a1': A1, 'tag': TAG, 'day': DAY},
          open(f'{P}/build.json', 'w'), ensure_ascii=False)
# The owner's no-repeat rule, checked in code before a frame is rendered (Dec 8): an ayah may air
# once a day. A rebuild of this same slot is not a clash, so its own tag is skipped.
import day_ranges
day_ranges.check_free(S, A0, A1, tag=TAG)

import backgrounds as BG
import render as R
# Cutting the background is 40-70 s of ffmpeg, and a retry used to spend its whole window on it
# before the render even started. Reuse a background that is newer than the audio; its clips are
# already recorded as used, so uniqueness still holds. Delete base.mp4 to force a fresh set.
def _base_ready():
    b = f'{P}/base.mp4'
    return (os.path.exists(b) and os.path.getsize(b) > 0
            and os.path.getmtime(b) > os.path.getmtime(f'{P}/audio.wav')
            and os.path.exists(f'{P}/base_ids.json'))


def _fresh_background():
    """Cut a new background, replacing whatever set the folder held."""
    for f in (f'{P}/base.mp4', f'{P}/base_ids.json'):
        try:
            os.remove(f)
        except OSError:
            pass
    got = BG.make_background(f'{P}/base.mp4', T + 2, f'short-{S}-{A0}-{A1}', n_clips=BG.CLIPS_PER_VIDEO)
    json.dump({'ids': got}, open(f'{P}/base_ids.json', 'w'))
    return got


if _base_ready():
    ids = json.load(open(f'{P}/base_ids.json'))['ids']
    # Same rule as the long: a cached base is judged, not trusted. never_repeats only ran when the
    # background was cut, so a base that loops could render again and again.
    try:
        _v = BG.judge_base(f'{P}/base.mp4', ids)
    except Exception as exc:
        _v = {'ok': False, 'why': 'the judge could not read the base: %s' % exc}
    if _v.get('ok'):
        print('background cached and judged:', f'{P}/base.mp4', ids)
    else:
        print('cached background failed its own rule (%s) - cutting a fresh one'
              % _v.get('why'), flush=True)
        ids = _fresh_background()
else:
    ids = _fresh_background()
out = f'{P}/short_{TAG}.mp4'


def _right_shape(f):
    """A short must be 1080x1920 or it never reaches the Shorts feed.

    A file left by the old landscape look has the right duration, so a skip that only compared
    durations kept it: surah67/s1 held a 1024x576 short from Dec 4 and the Dec 9 board read that
    slot as broken instead of due for a rebuild. The skip now checks the shape too.
    """
    import geom
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height', '-of', 'csv=p=0', f], capture_output=True, text=True)
    return (r.stdout or '').strip() == '%d,%d' % (geom.CW, geom.CH)


# A finished build is finished. Without this, re-running the command on a short that already has
# its file starts the render over at segment 0 and can overwrite a verified slot.
def _same_range(f):
    """True when the file beside the build was made from the ayahs this run asks for."""
    try:
        was = json.load(open(f'{P}/build.json', encoding='utf-8'))
    except (OSError, ValueError):
        return True
    return (was.get('surah'), was.get('a0'), was.get('a1')) == (S, A0, A1)


def _still_readable(f):
    """Judge the finished file again instead of trusting its name.

    The readability gate runs on the render path only, so a file cut from footage that no longer
    passes - a clip denied after the render, a base that was replaced - was handed out as READY.
    """
    try:
        R.gate(f, samples=12)
        return True
    except RuntimeError as exc:
        print('already-rendered file failed the readability gate (%s) - rendering again' % exc,
              flush=True)
        try:
            os.remove(f)
        except OSError:
            pass
        return False


if (os.path.exists(out) and not os.environ.get('AYAT_FORCE') and _same_range(out)
        and abs(R.duration(out) - T) <= 0.5 and _right_shape(out) and _still_readable(out)):
    print('already rendered: %s (%.1f s) - set AYAT_FORCE=1 to rebuild' % (out, R.duration(out)),
          flush=True)
else:
    # Segmented and resumable: a render that outlives the call that started it continues on the
    # next run instead of leaving a file that plays and is short. AYAT_RENDER_BUDGET caps one
    # run's wall clock; AYAT_SEG sets the segment length.
    tries = max(1, int(os.environ.get('AYAT_BG_TRIES', '3')))
    for attempt in range(1, tries + 1):
        res = R.render_split(P, out, T, seg=float(os.environ.get('AYAT_SEG', '18')), fps=30,
                             crf=22, audio_bitrate='192k', channels=2,
                             budget=float(os.environ['AYAT_RENDER_BUDGET'])
                             if os.environ.get('AYAT_RENDER_BUDGET') else None)
        if res is None:
            print('render not finished: run the same command again to continue', flush=True)
            sys.exit(3)
        R.verify(out, T)
        try:
            R.gate(out)
            break
        except RuntimeError as exc:
            # The footage failed, not the build: white text could not hold over it. Deny those
            # clips so no later video inherits them, cut a fresh set and render again. Before
            # this the build raised and the same too-bright clips stayed in the pool.
            print('readability gate failed (%s): denying %s (attempt %d of %d)'
                  % (exc, ids, attempt, tries), flush=True)
            BG.deny(ids, 'readability gate on short-%d-%d-%d' % (S, A0, A1))
            BG.release('short-%d-%d-%d' % (S, A0, A1))
            # Removed even on the last attempt: a file that failed the gate must not be found
            # by the next run's "already rendered" check and taken for a finished short.
            try:
                os.remove(out)
            except OSError:
                pass
            if attempt >= tries:
                raise
            ids = _fresh_background()
# X's one-step attach has a hard 25 MB ceiling (Main, Dec 9 22:44) and a file over it has to take
# the in-page route, which fails. CRF 22 alone does not bound the file: a detailed background came
# out at 17.2 Mbps on Dec 11 (82.9 MB for 38 s) while a smooth one at the same CRF was 1.9 Mbps. So
# the size is checked here and a file over the ceiling is re-encoded to fit, at the same duration,
# resolution, fps and audio layout. Nothing about the picture's content changes - only the bitrate
# the encoder spends on it, which X re-compresses anyway.
X_ATTACH_CEILING = 24_500_000


def _fit_attach_ceiling(out, T):
    size = os.path.getsize(out)
    if size <= X_ATTACH_CEILING:
        return size
    target_bps = int((X_ATTACH_CEILING - 300_000) * 8 / max(T, 1))
    tmp = out + '.cap.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', out, '-c:v', 'libx264', '-preset',
                    'veryfast', '-b:v', str(target_bps), '-maxrate', str(target_bps),
                    '-bufsize', '8M', '-c:a', 'aac', '-b:a', '128k', '-ar', '44100', '-ac', '2',
                    '-movflags', '+faststart', tmp], check=True)
    if abs(R.duration(tmp) - T) > 0.5:
        os.remove(tmp)
        raise RuntimeError('the size-capped copy does not match the render duration')
    os.replace(tmp, out)
    print('capped for X: %.1f MB -> %.1f MB at %d kbps' % (size / 1e6,
                                                           os.path.getsize(out) / 1e6,
                                                           target_bps // 1000), flush=True)
    return os.path.getsize(out)


_fit_attach_ceiling(out, T)
# Main, Dec 5: the 1080x1920 check is mandatory, not advisory. A 16:9 short never reaches the
# Shorts feed, so this fails the build instead of leaving it to whoever uploads.
subprocess.run([sys.executable, f'{HERE}/check_video.py', out, '--platform', 'youtube',
                '--max-min', '3', '--aspect', 'vertical'], check=True)
print(R.summary(out, T, ids, 30))
# Record which chapter folder this slot came from. The board used to guess one folder for the whole
# day, so a day whose shorts come from different chapters read as "missing" on every slot but one.
plan_dir = f'{D}/plan'
os.makedirs(plan_dir, exist_ok=True)
# The day the video is FOR, not the day it was built: a Friday short built on Thursday night was
# filed under Thursday's plan, so Thursday's plan pointed at Friday's ranges and Thursday's own
# history was overwritten (audit, Dec 10).
plan_path = f'{plan_dir}/{DAY}.json'
try:
    plan = json.load(open(plan_path, encoding='utf-8'))
except (OSError, ValueError):
    plan = {}
plan[TAG] = M
json.dump(plan, open(plan_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('slot folder recorded:', plan_path, TAG, '=', M)
print(out, round(T, 1), 's', os.path.getsize(out), 'bytes', ids)
# The two commands that used to be remembered by whoever was awake at 5am.
# The uploaded file's own name is what TikTok copies into the caption box, so a build that ends
# with short_v1.mp4 in the name puts "short_v1" in front of the Arabic caption. Hand over a copy
# named from the surah label and ayah range instead; log_post keeps recording the original path.
label = os.environ.get('AYAT_LABEL', f'سورة {S}')
clean = f'/tmp/ayat-upload/{label} {A0}-{A1}.mp4'
os.makedirs('/tmp/ayat-upload', exist_ok=True)
shutil.copy2(out, clean)
print('upload this copy, its name is clean:', clean)
print('next:  python3 log_post.py check --platform youtube --file %s' % out)
print('       after upload: python3 verify_post.py URL  &&  python3 log_post.py add ... --url URL')
