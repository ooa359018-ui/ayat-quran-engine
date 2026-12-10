# The night-before board: will tomorrow's six slots actually be able to go out?
#   python3 prep.py --day 2026-12-06 --media-dir /downloads/ayat/surah36 \
#                   --captions /downloads/ayat/captions/2026-12-06
#
# A slot fails in the morning in one of four ways, and all four are visible the evening before:
# the file is missing or truncated, it has the wrong shape for the platform (a Short that is not
# 1080x1920 never reaches the Shorts feed), it is over the browser upload cap for the long without a
# proven transport, or the caption it uploads with is missing, empty, or too long for its platform. This checks all four per
# slot and prints one board, so the 6pm prep ends in READY or a named blocker instead of a morning
# surprise. Exit 0 = every slot ready. Exit 1 = at least one blocker, listed by slot.
import datetime, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import captions

# The owner's schedule in Cairo time. Each slot names the render that carries it and the prefix its
# caption files use; both are conventions the build already follows.
SLOTS = [
    ('05:00', 'short', 's1/short_s1.mp4', 's1'),
    ('12:00', 'short', 's2/short_s2.mp4', 's2'),
    ('16:00', 'short', 's3/short_s3.mp4', 's3'),
    ('20:00', 'long', 'full/upload.mp4', 'long'),
    ('22:00', 'short', 's4/short_s4.mp4', 's4'),
    ('01:00', 'short', 's5/short_s5.mp4', 's5'),
]
CAPTION_FIELDS = ('title', 'youtube_description', 'tiktok', 'x')

# Platform limits that a wrong caption hits silently: the platform cuts the text, so the post goes
# out looking truncated rather than failing. YouTube title 100, description 5000, TikTok 2200,
# X 280 characters.
CAPTION_LIMITS = {'title': 100, 'youtube_description': 5000, 'tiktok': 2200, 'x': 280}

# The browser route caps the upload well below TikTok's own limit; the noon long ships as a second,
# smaller encode for that reason (see preflight.BROWSER_MB_CAP).
BROWSER_MB_CAP = 25.0
# The cap is ours, not YouTube's. The noon long normally ships as a second, packed encode to fit it,
# but a long meant to go out at full quality has to be allowed over the cap - and only when the
# in-page chunked transport has actually carried a file that large. The Dec 7 transport test writes
# this record; until it does, "unproven" is the answer and the slot stays blocked. A plan is not a
# proof, and a size blocker that reads like ordinary packing is how a decision gets lost.
TRANSPORT_RESULT = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'),
                                'transport_result.json')


def transport_proof(need_bytes):
    """Has the chunked transport actually carried a file this large? Returns (ok, detail)."""
    try:
        with open(TRANSPORT_RESULT, encoding='utf-8') as fh:
            r = json.load(fh)
    except FileNotFoundError:
        return False, ('the in-page chunked upload is unproven: no result at %s, which the '
                       'transport test writes' % TRANSPORT_RESULT)
    except Exception as exc:
        return False, 'the transport result at %s is unreadable (%s)' % (TRANSPORT_RESULT, exc)
    got = int(r.get('bytes') or 0)
    if not r.get('ok'):
        return False, 'the transport result records a failed upload (%s)' % (r.get('note') or 'no note')
    if got < need_bytes:
        return False, ('the transport has carried %.1f MB; this file is %.1f MB'
                       % (got / 1e6, need_bytes / 1e6))
    return True, 'the transport carried %.1f MB on %s' % (got / 1e6, r.get('ts') or 'an unrecorded date')
# A render shorter than the audio sitting next to it was cut off mid-write.
SHORTFALL_S = 0.5
AUDIO_NAMES = ('audio.wav', 'audio.m4a', 'audio.mp3', 'audio.opus')


def probe(f):
    """Duration, size and shape of a render, or Nones when ffprobe cannot read it."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'format=duration:stream=codec_type,width,height,r_frame_rate',
                        '-of', 'json', f], capture_output=True, text=True)
    info = {'duration': None, 'width': None, 'height': None, 'fps': None, 'audio': False}
    try:
        data = json.loads(r.stdout or '{}')
    except ValueError:
        return info
    try:
        info['duration'] = float(data.get('format', {}).get('duration'))
    except (TypeError, ValueError):
        pass
    for s in data.get('streams', []):
        if s.get('codec_type') == 'audio':
            info['audio'] = True
        if s.get('codec_type') == 'video' and not info['width']:
            info['width'], info['height'] = s.get('width'), s.get('height')
            num, _, den = (s.get('r_frame_rate') or '').partition('/')
            try:
                info['fps'] = round(float(num) / float(den or 1), 2)
            except (TypeError, ValueError, ZeroDivisionError):
                pass
    return info


def find_audio(video):
    d = os.path.dirname(os.path.abspath(video))
    for n in AUDIO_NAMES:
        p = os.path.join(d, n)
        if os.path.exists(p):
            return p
    return None


def pack_hint(video):
    """The exact command when only the browser copy is missing and the master is already there.

    The noon long ships as a second, smaller encode (upload.mp4) built from small.mp4. On Dec 8
    that build was the last blocker on the board and the board only said "no file at ...", so the
    fix had to be worked out under time pressure. pack_chunked.py is resumable, and it needs the
    master's path, which the board already knows.
    """
    if os.path.basename(video) != 'upload.mp4':
        return None
    master = os.path.join(os.path.dirname(video), 'small.mp4')
    if not os.path.exists(master):
        return None
    return ('the master is already rendered: build the browser copy with '
            'AYAT_RENDER_BUDGET=90 python3 pack_chunked.py %s %s and run it again until it prints '
            'its summary' % (master, video))


def stale_upload(video):
    """True when the browser copy predates the master it must have been packed from.

    prep compared the copy only to audio.wav, so rebuilding the master left the previous
    upload.mp4 in place with a matching duration: the evening board said READY and the morning
    shipped the previous build's picture. The master is the copy's source, so a copy older than
    the master is stale whatever its duration says.
    """
    if os.path.basename(video) != 'upload.mp4':
        return False
    master = os.path.join(os.path.dirname(video), 'small.mp4')
    if not os.path.exists(master) or not os.path.exists(video):
        return False
    return os.path.getmtime(master) > os.path.getmtime(video) + 5


# Main, Dec 6: "Audio floor for a long is 64 kbps mono, and I would rather have 96. If a higher
# audio rate cannot fit, the canvas and video bitrate come down, not the audio." The packer chooses
# in that order, but a pack made any other way (pack_chunked.py, a hand-run ffmpeg) never met the
# rule, and Ta-Ha sat at 34 kbps audio with a READY row because the only thing watching this was a
# note nobody had to act on. A note is not a rule; this is.
AUDIO_FLOOR_KBPS = 64
AUDIO_TARGET_KBPS = 96


def audio_floor_blocker(kind, audio_kbps):
    """Why this audio rate may not ship, or None when it may.

    The floor is Main's rule for the long. A short runs well above it, so the rule stays where he
    put it rather than spreading to files he never named. An unreadable rate is not a refusal: the
    loudness and audio-stream checks catch a file whose audio cannot be read at all.
    """
    if kind != 'long' or not audio_kbps:
        return None
    if audio_kbps < AUDIO_FLOOR_KBPS - 1:
        return ('audio is %dk, under the %dk floor Main set on Dec 6: the canvas and the video '
                'rate give way to the recitation, never the other way round (repack it with '
                'pack_upload.py)' % (audio_kbps, AUDIO_FLOOR_KBPS))
    return None


def stream_kbps(path):
    """(video_kbps, audio_kbps) as actually encoded, or (None, None) when it cannot be read.

    Main, Dec 6: the recitation is the product, so the board has to show when the size cap forced
    the audio down. Reading the file beats trusting the packer's own arithmetic.
    """
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,bit_rate',
                              '-of', 'csv=p=0', path],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return None, None
    v = a = None
    for line in (out or '').splitlines():
        parts = [p.strip() for p in line.split(',')]
        if len(parts) < 2 or not parts[1].isdigit():
            continue
        if parts[0] == 'video':
            v = int(parts[1]) // 1000
        elif parts[0] == 'audio':
            a = int(parts[1]) // 1000
    return v, a


def check_slot(slot, kind, rel, prefix, media_dir, captions_prefix):
    """One slot's blockers and the line that reports it."""
    video = os.path.join(media_dir, rel)
    blockers, notes = [], []
    if not os.path.exists(video):
        blockers.append('no file at %s' % video)
        hint = pack_hint(video)
        if hint:
            blockers.append(hint)
        return blockers, '%-5s %-5s BLOCKED  missing %s' % (slot, kind, rel)
    # A background that has already been published may never appear again (FORMAT.md rule 3).
    # Finding that out at 05:00 is too late, so the board refuses the slot the night before.
    try:
        import backgrounds as BG
        ids_p = os.path.join(os.path.dirname(video), 'base_ids.json')
        if os.path.exists(ids_p):
            ids = json.load(open(ids_p, encoding='utf-8')).get('ids') or []
            BG.assert_fresh(ids, os.path.basename(os.path.dirname(video)))
    except RuntimeError as exc:
        blockers.append(str(exc))
    except Exception:
        pass
    size_mb = os.path.getsize(video) / 1e6
    if size_mb <= 0:
        blockers.append('file is empty')
    if kind == 'short' and size_mb > BROWSER_MB_CAP:
        # X's one-step attach stops at 25 MB (Main, Dec 9 22:44). Over it a short needs the
        # in-page chunk route, which attached the file on Dec 9 but left X's Post button
        # disabled for minutes, so the short never reached X. A note, not a blocker: YouTube
        # takes the file either way, and the fix is a capped short render.
        notes.append('%.1f MB is over the %.0f MB X attach cap, so X needs the in-page route '
                     'that failed on Dec 9' % (size_mb, BROWSER_MB_CAP))
    info = probe(video)
    dur = info['duration']
    if not dur:
        blockers.append('ffprobe cannot read a duration (unreadable or still being written)')
    w, h = info['width'], info['height']
    if kind == 'short':
        if (w, h) != (1080, 1920):
            blockers.append('%sx%s is not 1080x1920, so it will not reach the Shorts feed' % (w, h))
        # The rule is about CLAIMED AUDIO, not about long Shorts: YouTube's creator page says an
        # over-one-minute Short with an active copyright claim of any type is blocked globally,
        # unplayable, not recommended and not monetizable, with no channel penalty for the block
        # itself (support.google.com/youtube/answer/15424877, and answer/13053317 from the rights
        # side). Every claimed Abdul Basit upload we checked carried an audio claim; the Ar-Rahman
        # short of Dec 5 carried none, so claims are not automatic. If the audio question is ever
        # settled, this line is what to revisit, and the longer cuts can come back.
        # Until then it is a duration line, not a size line: 80.6 s of Al-Mulk was READY on this
        # board an hour before its slot. The measured seconds already print beside the dimensions
        # in the line below; this makes them a verdict.
        if dur and dur >= 60.0:
            blockers.append('%.1f s is over 60.0 s: a Short with claimed audio must be under a '
                            'minute, so re-cut to complete ayahs that fit' % dur)
    else:
        if not w or not h:
            blockers.append('no readable video stream, so the 16:9 shape is unproven')
        elif w <= h:
            blockers.append('%sx%s is not landscape 16:9' % (w, h))
        if size_mb > BROWSER_MB_CAP:
            ok, why = transport_proof(os.path.getsize(video))
            if ok:
                notes.append('%.1f MB is over the %.0f MB browser cap and is allowed: %s'
                             % (size_mb, BROWSER_MB_CAP, why))
            else:
                blockers.append('%.1f MB is over the %.0f MB browser upload cap and the big upload '
                                'is unproven (%s)' % (size_mb, BROWSER_MB_CAP, why))
        if stale_upload(video):
            blockers.append('the browser copy is older than the master it is packed from: '
                            'rebuild it with pack_chunked.py')
        # The picture check belongs on the file that uploads, every time (Main, Dec 8 06:53): a pack
        # can be small enough, the right shape, and still have thrown the picture away. The first
        # Al-Hadid pack was 864x486 at 131 kbps and turned the lake into flat blocks; nothing here
        # would have stopped it.
        master = os.path.join(os.path.dirname(video), 'small.mp4')   # the long's master sits beside the pack
        if os.path.exists(master) and dur:
            try:
                import packcheck
                pk = packcheck.compare(master, video)
                if pk.get('ok') is False:
                    blockers.append(pk['why'])
                elif pk.get('ok') is True:
                    notes.append('picture holds: %s' % pk['why'])
                else:
                    blockers.append('picture check could not run: %s' % pk.get('why'))
            except Exception as exc:            # a broken check must not read as a pass
                blockers.append('picture check failed to run: %s' % exc)
        else:
            blockers.append('no master beside the pack, so the picture check cannot run')
        # A long's custom thumbnail is the part of the upload that decides whether anyone clicks,
        # and the step lived only in an instruction: the Dec 5 long's thumb.jpg was built and
        # never uploaded, so Studio still offered "Set a thumbnail" on a published video. Making
        # the artifact a certification requirement is what keeps it from being skipped again.
        thumb = os.path.join(media_dir, 'thumb.jpg')
        if not os.path.exists(thumb):
            blockers.append('no thumbnail at %s: build it with thumb.py before the slot' % thumb)
        else:
            ti = probe(thumb)
            if (ti['width'], ti['height']) != (1280, 720):
                blockers.append('thumbnail is %sx%s, not 1280x720'
                                % (ti['width'], ti['height']))
            else:
                # Same legibility rule thumb.py applies when it builds one. A thumbnail built by
                # hand or copied from a video frame otherwise reaches the channel unchecked.
                try:
                    import thumbgate
                    prob = thumbgate.problem(thumb)
                except Exception as e:
                    prob = 'could not be checked (%s)' % e
                if prob:
                    blockers.append('thumbnail %s' % prob)
        if dur and dur < 540:
            # A complete surah can still be short: Ar-Rahman runs 571 s and Al-Waqiah 566 s. The
            # slot wants roughly nine minutes or more, so the board says the length out loud.
            notes.append('%.1f min, short for the noon slot' % (dur / 60.0))
    if dur and not info['audio']:
        blockers.append('no audio stream: the file would go out silent')
    if dur and kind == 'long':
        # Both numbers on the board line, so a pack that bought canvas with the recitation shows up
        # as that rather than as a good-looking row.
        vk, ak = stream_kbps(video)
        if vk and ak:
            notes.append('audio %dk video %dk' % (ak, vk))
            low = audio_floor_blocker(kind, ak)
            if low:
                blockers.append(low)
            elif ak < AUDIO_TARGET_KBPS:
                notes.append('audio is under the 96k he would rather have: the size cap forced it down')
    audio = find_audio(video)
    if audio:
        ad = probe(audio)['duration']
        if dur and ad and ad - dur > SHORTFALL_S:
            blockers.append('render is %.1f s shorter than its audio: truncated, rebuild it'
                            % (ad - dur))
    else:
        notes.append('no source audio beside the render, length unproven')
    # The evening is the last point where a loudness problem can still be fixed: the build only
    # warns (a 4:30 failure would drop the 5 AM slot) and so does the slot preflight. Strict here,
    # so the board goes BLOCKED with a night to spare instead of shipping a whisper at noon.
    if dur:
        cv = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                           'check_video.py'),
              video, '--platform', 'youtube',
              '--aspect', 'vertical' if kind == 'short' else 'landscape',
              '--max-min', '3' if kind == 'short' else '720', '--strict-audio']
        try:
            r = subprocess.run(cv, capture_output=True, text=True)
            out = (r.stdout or '') + (r.stderr or '')
            m = re.search(r'audio: (-?[\d.]+) LUFS', out)
            if m:
                notes.append('%s LUFS' % m.group(1))
            if r.returncode != 0:
                why = [ln.strip().lstrip('- ').strip() for ln in out.splitlines()
                       if ln.strip().startswith('-') or 'WARN' in ln]
                blockers.append('audio/video check: '
                                + ('; '.join(why[:3]) or 'check_video.py failed'))
        except Exception as exc:                  # a crashing check must not pass as a ready slot
            blockers.append('audio/video check crashed: %s' % exc)
    # Captions: every field the slot uploads with has to exist and fit its platform.
    have = 0
    for field in CAPTION_FIELDS:
        path = '%s_%s_%s.txt' % (captions_prefix, prefix, field)
        if not os.path.exists(path):
            blockers.append('no caption file %s' % os.path.basename(path))
            continue
        text = open(path, encoding='utf-8').read().strip()
        if not text:
            blockers.append('caption file %s is empty' % os.path.basename(path))
            continue
        limit = CAPTION_LIMITS.get(field)
        if limit and len(text) > limit:
            blockers.append('%s caption is %d characters, over the %d the platform shows'
                            % (field, len(text), limit))
            continue
        # The same rules the build applies, re-run the night before: a caption that carries a
        # file name or stores its hashtag block twice is refused at upload, and finding it here
        # leaves the evening to fix it instead of the five minutes before a slot.
        try:
            captions.check_caption(text, '%s %s' % (prefix, field))
        except SystemExit as e:
            blockers.append(str(e))
            continue
        have += 1
    line = '%-5s %-5s %-8s %-18s %6.1fs %sx%s %5.1f MB  captions %d/%d' % (
        slot, kind, 'READY' if not blockers else 'BLOCKED', rel,
        dur or 0, w or '?', h or '?', size_mb, have, len(CAPTION_FIELDS))
    if notes:
        line += '  (' + '; '.join(notes) + ')'
    return blockers, line


def pause_line():
    """Platforms we are deliberately not posting to today, so a slot does not look half-done.

    The terms live in tiktok_pause.json and are read by pause.line(), which the slot runner and
    status also call: a pause that only the board knows about is a pause a slot can miss.
    """
    import pause
    return pause.line()


def pool_line():
    """How many days of backgrounds are left, so a dry pool shows up the night before, not at 5am.

    Tomorrow's files are already rendered, so a short pool does not block them: it blocks the day
    after. The board says so in days rather than clips because a clip count reads like a
    comfortable margin when it is not. Since Dec 8 a video spends one clip, not three: one
    background runs the whole video (FORMAT.md), so the runway is three times longer than the
    numbers this line used to produce.
    """
    import backgrounds
    per_video = int(os.environ.get('AYAT_CLIPS_PER_VIDEO', '1'))
    # The long used to ask make_part for six clips against the shorts' three, which is why the two
    # numbers are still separate here. Both are one now, and the split stays so the board keeps
    # reading the right number if a build ever asks for more again.
    long_clips = int(os.environ.get('AYAT_LONG_CLIPS', '1'))
    # Five shorts and the long make the six slots of a day (Main, Dec 9); the old default of 2
    # was the three-slot day.
    shorts = int(os.environ.get('AYAT_SHORTS_PER_DAY', '5'))
    per_day = per_video * shorts + long_clips
    try:
        free_list = backgrounds.free_clips()
    except Exception as exc:                      # a broken pool must not stop a prep run
        return 'pool  ? clips free (could not read pool.json: %s)' % exc, []
    # The number that matters is the clips that can carry a short without a stretch past the
    # ceiling (Main, Dec 9): 176 free clips read as 58 days when the buildable truth was about 10.
    # A short runs up to 60 s, so a clip needs 60 / MAX_SLOW seconds of source.
    need = float(os.environ.get('AYAT_MAX_SHORT_S', '54')) / backgrounds.MAX_SLOW
    durs = backgrounds._clip_durations()
    fresh = False
    for c in free_list:                           # measure a new clip once; the cache keeps it
        if c not in durs:
            d = backgrounds._dur(os.path.join(backgrounds.D, 'pool', c + '.mp4'))
            if d:
                durs[c] = round(d, 3); fresh = True
    if fresh:
        try:
            json.dump(durs, open(backgrounds.DUR_CACHE, 'w'), indent=0, sort_keys=True)
        except Exception:
            pass
    buildable = sum(1 for c in free_list if durs.get(c, 0.0) >= need)
    unmeasured = sum(1 for c in free_list if c not in durs)
    free = len(free_list)
    videos, days = buildable // per_video, buildable // per_day
    line = ('pool  %d clips free, %d long enough for a %.0f s short (need %.0f s of source at %.1fx) = '
            '%d day(s) buildable at %d clips a day'
            % (free, buildable, need * backgrounds.MAX_SLOW, need, backgrounds.MAX_SLOW, days, per_day))
    if unmeasured:
        line += ' (%d clip(s) not measured yet, counted as too short)' % unmeasured
    warn = []
    if days < 5:
        warn.append('background pool has %d day(s) left: fetch and vet clips before it runs dry'
                    % days)
    return line, warn


CC0_CHAPTERS = 92          # the CC0 Aaqib set the channel may air; see AUDIO_RIGHTS.md


def rotation_line(day):
    """How far ahead the surah rotation still has something to plan.

    The rotation is the one thing that runs out silently: the board can say READY for a day whose
    surah does not exist yet. Walk the queue forward from the asked date and name the last day it
    can fill, so the evening prep can say "add surahs" days before a morning has nothing to post.
    """
    import queue as q
    try:
        d = q.load()
        d0 = datetime.date.fromisoformat(day)
        last = None
        for i in range(0, 200):
            dt = d0 + datetime.timedelta(days=i)
            if not q.pick(d, dt):
                break
            last = dt
    except Exception as exc:                      # a broken queue must not stop a prep run
        return 'rotation  ? (could not read the queue: %s)' % exc, []
    if last is None:
        return ('rotation  nothing planned from %s' % day,
                ['the surah rotation has nothing left: add surahs to surah_queue.json'])
    line = 'rotation  planned through %s (%d day(s) from %s)' % (
        last.isoformat(), (last - d0).days + 1, day)
    # The count, not just the runway (auditor, Dec 11): the rotation held 29 chapters against the
    # 92 CC0 chapters the channel may air (AUDIO_RIGHTS.md), and a bare "planned through" date
    # hid that. Say how many are queued against the universe so a short queue is visible while
    # there is still a month of runway.
    try:
        spent = {u.get('n') for u in d.get('used', [])}
        queued = len([e for e in d.get('rotation', [])
                      if e.get('n') not in spent and e.get('n') != 18])
        line += ' - %d of %d CC0 chapters queued' % (queued, CC0_CHAPTERS)
    except Exception:
        pass
    warn = []
    if (last - d0).days < 5:
        warn.append('the surah rotation runs out after %s: add surahs to surah_queue.json'
                    % last.isoformat())
    return line, warn


def _queue_module():
    """queue.py, loaded by path.

    This repo's queue.py shadows the stdlib queue that other modules here import, so a plain
    `import queue` can hand back the stdlib module; pick() then raises AttributeError, the board
    reads "could not read the queue" and quietly falls back to no folder for the day.
    """
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'queue.py')
    spec = importlib.util.spec_from_file_location('ayat_queue', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def surah_dir(day):
    """The folder the queue says holds that date's renders, and why, or (None, reason)."""
    q = _queue_module()
    try:
        e = q.pick(q.load(), datetime.date.fromisoformat(day))
    except Exception as exc:                      # a broken queue must not stop a prep run
        return None, 'could not read the queue: %s' % exc
    if not e:
        return None, 'the surah rotation is exhausted, so there is nothing planned for that date'
    return '/downloads/ayat/surah%d' % e['n'], 'surah %d %s (%s)' % (e['n'], e['name'], e['reason'])


def board(day, media_dir=None, captions_prefix=None):
    """One day's board. Prints its lines, returns ({slot: blockers}, [warnings]).

    Split out of main so the prep can walk several days in one run. A board that only ever looks
    at the day it is handed let Dec 9 fall between two preps: the 18:00 run checked Dec 7, found it
    unbuilt, rebuilt it, and no board ever mentioned the day after next. Shape is asserted per slot
    and the measured dimensions are printed on the line, so a 1024x576 file sitting in a vertical
    short slot is a named blocker rather than something discovered at render time.
    """
    if not media_dir:
        media_dir, why = surah_dir(day)
        if not media_dir:
            print('%s  %s (pass --media-dir to check a specific folder)' % (day, why))
            return {'all': ['no media folder: %s' % why]}, []
        from_queue = why
    else:
        from_queue = None
    captions_prefix = captions_prefix or '/downloads/ayat/captions/%s' % day
    # A day's shorts may come from different chapters - the six-slot board allows that as long as
    # no ayah airs twice - so one chapter folder for the whole day is the wrong assumption. The
    # build records which folder each slot came from in plan/<day>.json; the board reads the slot's
    # own folder and only falls back to the day's single folder when there is no plan entry.
    plan = {}
    plan_path = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'plan', day + '.json')
    if os.path.exists(plan_path):
        try:
            plan = json.load(open(plan_path, encoding='utf-8'))
        except (OSError, ValueError) as exc:
            print('  warning: could not read %s: %s' % (plan_path, exc))
    print('%s  media %s  captions %s_*' % (day, media_dir, captions_prefix))
    if from_queue:
        print('  media folder from the queue: %s' % from_queue)
    if plan:
        print('  per-slot folders from %s: %s'
              % (plan_path, ', '.join('%s=%s' % (k, os.path.basename(v))
                                      for k, v in sorted(plan.items()))))
    bad, titles = {}, {}
    for slot, kind, rel, prefix in SLOTS:
        sdir = plan.get(prefix) or media_dir
        blockers, line = check_slot(slot, kind, rel, prefix, sdir, captions_prefix)
        print(line)
        path = '%s_%s_title.txt' % (captions_prefix, prefix)
        if os.path.exists(path):
            titles.setdefault(open(path, encoding='utf-8').read().strip(), []).append(slot)
        if blockers:
            bad[slot] = blockers
    pool_text, pool_warn = pool_line()
    print(pool_text)
    pl = pause_line()
    if pl:
        print('pause ' + pl)
    rot_text, rot_warn = rotation_line(day)
    print(rot_text)
    # Two slots shipping the same title is how a copy-paste between caption files reaches the
    # feed: the 5am and 10am shorts are different ayat and must not share a title.
    for title, slots in titles.items():
        if title and len(slots) > 1:
            bad.setdefault(slots[-1], []).append(
                'same title as %s (%r): the slots are different ayat' % (slots[0], title[:60]))
    return bad, pool_warn + rot_warn


def lead_warning(day):
    """Say it on the day the build has to start, not the day it has to ship.

    A long over twenty minutes needs two days of lead. Without this line the first anyone hears
    about it is a board that reads BLOCKED on the evening before, which is one evening too late.
    """
    try:
        import queue as q
        media_dir, _ = surah_dir(day)
        if not media_dir:
            return None
        n = int(os.path.basename(media_dir).replace('surah', ''))
        est = q.est_long_seconds(n)
        lead = q.lead_days(n)
        if not est or lead < 2:
            return None
        if os.path.exists(os.path.join(media_dir, 'full', 'upload.mp4')):
            return None
        days_left = (datetime.date.fromisoformat(day) - datetime.date.today()).days
        if days_left > lead:
            return None
        return ('surah %d is about %.0f min and needs %d days of build lead, %d day(s) left: '
                'start it now with make_part.py %d <ayahs> 1 <ayahs> full'
                % (n, est / 60.0, lead, max(days_left, 0), n))
    except Exception as exc:                      # a broken timing table must not stop a prep run
        return 'build-lead check could not run: %s' % exc


def main(argv):
    args, i = {}, 1
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv):
            args[a[2:]] = argv[i + 1]; i += 2
        else:
            i += 1
    start = args.get('day') or (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    walk = int(args.get('walk') or 1)
    # A single day keeps the old behaviour, including --media-dir. Walking several days asks the
    # queue for each day's folder, because a folder is per surah and a shared one would check
    # tomorrow's renders against the wrong surah.
    media_dir = args.get('media-dir') if walk == 1 else None
    captions = args.get('captions') if walk == 1 else None
    # The pool is checked before any day is walked: a denied slug sitting in it blocks the prep
    # and is named here, instead of a selftest noticing after a video has been built around it.
    try:
        from framecheck import pool_gate
        pool_bad = pool_gate()
    except Exception as exc:
        pool_bad = ['the pool gate could not run: %s' % exc]
    if pool_bad:
        print('NOT READY')
        for b in pool_bad:
            print('  pool: %s' % b)
        return 1
    base = datetime.date.fromisoformat(start)
    bad, warns = {}, []
    for k in range(walk):
        day = (base + datetime.timedelta(days=k)).isoformat()
        if k:
            print('')
        d_bad, d_warn = board(day, media_dir, captions)
        bad.update(d_bad)
        warns.extend(d_warn)
        lead = lead_warning(day)
        if lead:
            warns.append(lead)
    if bad:
        print('NOT READY')
        for slot, blockers in bad.items():
            for b in blockers:
                print('  %s: %s' % (slot, b))
        # Warnings print on a blocked board too: the build-lead warning is most useful exactly
        # when something else is already blocking, and hiding it there is how a day gets missed.
        for w in warns:
            print('  warning: %s' % w)
        return 1
    print('READY')
    for w in warns:
        print('  warning: %s' % w)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
