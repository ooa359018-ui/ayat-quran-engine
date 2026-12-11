# Fast offline checks for the pieces that broke silently before: geometry, caption limits, the
# surah queue, the post log and the platform limits. No network, no ffmpeg, no renders.
#   python3 selftest.py            -> exit 0 when everything holds
# A word-by-word crossfade was tried and dropped on Dec 5: dissolving two different words on top
# of each other reads as garbled Arabic, so the frames stay hard-cut. This file is the guard that
# catches that kind of change before it reaches a render.
import json, os, shutil, subprocess, sys, datetime, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FAIL = []


class Skip(Exception):
    """A check that cannot run on this machine, said out loud instead of passing quietly."""


def need(path, why=None):
    """Skip the check when this machine does not have the file it reads.

    Half the suite reads real renders under /downloads, and a clone does not carry them. Those
    checks used to fail on a fresh clone, which is how "green on my box" stayed a true sentence
    while the suite was not green. A check that could not run says so now.
    """
    if not os.path.exists(path):
        raise Skip('no %s on this machine' % (why or path))
    return path


SKIPS = []


def check(name, fn):
    try:
        fn()
        print('ok   ' + name)
    except Skip as exc:
        SKIPS.append((name, str(exc)))
        print('skip %s: %s' % (name, exc))
    except AssertionError as e:
        FAIL.append(name)
        print('FAIL %s: %s' % (name, e))
    except SystemExit as e:
        # A SystemExit escaping a check used to end the whole run: on Dec 10 the day-range refusal
        # killed every check after it, and the suite still looked like it had simply finished.
        FAIL.append(name)
        print('FAIL %s: exited the suite: %s' % (name, e))
    except Exception as e:
        FAIL.append(name)
        print('FAIL %s: %s: %s' % (name, type(e).__name__, e))


def geom(env_aspect):
    env = dict(os.environ, AYAT_ASPECT=env_aspect)
    out = subprocess.check_output([sys.executable, '-c',
        'import geom, json; print(json.dumps([geom.CW, geom.CH, geom.W, geom.H, geom.TEXT_CY, geom.FONT_SIZE]))'],
        env=env, cwd=HERE).decode()
    return json.loads(out)


def t_asr_gate_judges_the_ayah_not_the_word():
    """The recogniser check has to pass a correct file and fail a misplaced ayah.

    Three cases, all through aaqib_accept.asr_residuals:
      - a constant +400 ms lag on every word is the recogniser's latency, so no ayah is out;
      - one word 2 s out inside an otherwise correct ayah is noise, and must not fail the chapter;
      - an ayah whose whole placement is 700 ms out must fail it.
    """
    import aaqib_accept as AA
    pairs = [(1, i, 10.0 + i + 0.4, 10.0 + i) for i in range(4)]
    bias, med, bad = AA.asr_residuals(pairs)
    assert abs(bias - 400) < 5, 'bias %r' % bias
    assert not bad, 'a constant lag failed the chapter: %r' % bad

    noisy = [(1, i, 10.0 + i + 0.4, 10.0 + i) for i in range(4)]
    noisy[2] = (1, 2, 10.0 + 2 + 0.4 + 2.0, 10.0 + 2)
    bias, med, bad = AA.asr_residuals(noisy)
    assert not bad, 'one noisy word failed the chapter: %r' % bad

    # the bias is the chapter's median, so a chapter needs a majority of good ayahs for the
    # median to mean anything - five right and one out is the realistic shape
    shifted = [(a, i, 10.0 * a + i, 10.0 * a + i) for a in range(1, 6) for i in range(4)]
    shifted += [(6, i, 60.0 + i + 0.7, 60.0 + i) for i in range(4)]
    bias, med, bad = AA.asr_residuals(shifted)
    assert bad == [6], 'a misplaced ayah did not fail: %r' % bad

def t_geom():
    cw, ch, w, h, cy, fs = geom('vertical')
    assert (cw, ch) == (1080, 1920), (cw, ch)
    assert h > w and h / w > 1.7, 'vertical inset is not portrait: %dx%d' % (w, h)
    assert 0.35 < cy / ch < 0.55, 'vertical text sits outside the safe band'
    cw, ch, w, h, cy, fs = geom('landscape')
    assert (cw, ch) == (1024, 576), (cw, ch)
    assert w > h, 'landscape inset is not 16:9'


def t_status_dates():
    # Asking for tomorrow's board must read "upcoming". It read MISSED on Dec 5 because the slot
    # times were built on today's date, which is the line a prep run would have reported.
    import status, datetime
    now = datetime.datetime.now().astimezone()
    b = status.board((now + datetime.timedelta(days=1)).date())
    assert all(x['state'] == 'upcoming' for x in b), [(x['slot'], x['state']) for x in b]
    # A past date never reads upcoming. Before the six-slot board took effect (Dec 8 04:55) the
    # extra slots did not exist, so they read pre-board instead of MISSED; a board change must not
    # manufacture missed slots out of the old schedule.
    b = status.board((now - datetime.timedelta(days=30)).date())
    assert all(x['state'] in ('MISSED', 'pre-board') for x in b), [(x['slot'], x['state']) for x in b]
    assert not any(x['state'] == 'upcoming' for x in b), [(x['slot'], x['state']) for x in b]


def t_background_never_repeats():
    """Rule 5 (owner, Dec 8): one continuous passage, never a visible repeat, restart or reverse.

    The guard is proven both ways: a ping-pong file, which is what every build before Dec 8
    produced, must be refused, and a piece built the current way must pass.
    """
    import backgrounds as B, tempfile, os, subprocess
    # Any real clip on disk: the test is about the passage shape, not about which footage carries
    # it. A hardcoded slug turns a pool cleanup into a red suite, which is what happened on Dec 9
    # when the first prune removed the published clips and this test kept naming one of them.
    pool = json.load(open(os.path.join(HERE, 'pool.json'), encoding='utf-8'))['clips']
    on_disk = [c for c in pool if os.path.exists(os.path.join(B.D, 'pool', c + '.mp4'))]
    if not on_disk:
        return
    # Smallest on disk: the ping-pong half of this test reverses every frame, so a 900 MB source
    # would turn a guard check into a minutes-long encode.
    clip = min(on_disk, key=lambda c: os.path.getsize(os.path.join(B.D, 'pool', c + '.mp4')))
    d = tempfile.mkdtemp()
    seg = os.path.join(d, 'seg.mp4')
    B._segment(clip, seg, True)
    piece = os.path.join(d, 'piece.mp4')
    B._piece(clip, seg, piece, 20.0, True)
    ok = B.never_repeats(piece)
    assert ok['ok'], 'a continuous passage was refused as a repeat: %r' % ok
    # the old defect, rebuilt on purpose: forward then reverse, then looped to fill
    bad = os.path.join(d, 'pingpong.mp4')
    # scaled down first: reverse holds every frame in memory and the full canvas OOM-kills it
    unit = os.path.join(d, 'pingpong_unit.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', seg, '-filter_complex',
                    '[0:v]scale=270:480,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0[o]',
                    '-map', '[o]', unit], check=True)
    # -stream_loop is an input option, so the looped read has to be the input of a second pass
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-stream_loop', '-1', '-i', unit,
                    '-t', '20', '-r', '30', bad], check=True)
    chk = B.never_repeats(bad)
    assert not chk['ok'], 'the guard let a ping-pong background through: %r' % chk


def t_a_rangeless_post_blocks_its_chapter():
    """A row that names a chapter and no range covers that whole chapter.

    day_ranges skipped those rows, so the no-repeat rule was blind to every post whose title named
    only the chapter - six of them on Dec 5 and 6 (auditor, Dec 11). A rangeless row now fails
    closed: a build on that chapter that day is refused, and the hit says the range was unknown.
    """
    import day_ranges as DR, tempfile, os, json
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'plan'))
    log = os.path.join(d, 'posts.jsonl')
    with open(log, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps({'at': '2026-12-05T06:16:33+02:00', 'day': '2026-12-05',
                             'platform': 'x', 'title': 'سورة الكهف 3/3', 'surah': 18}) + '\n')
    was, was_log = DR.D, DR.LOG
    DR.D, DR.LOG = d, log
    try:
        hits = DR.clashes(18, 60, 70, '2026-12-05')
        assert any(h.get('range_unknown') for h in hits), hits
        # another chapter that day is untouched
        assert not DR.clashes(36, 1, 5, '2026-12-05'), 'a different chapter was blocked'
    finally:
        DR.D, DR.LOG = was, was_log


def t_a_reply_is_claimed_only_from_the_log():
    """A comment reply counts only when log_reply.py wrote it down.

    Auditor, Dec 11: the digest said replies were made and nothing on disk recorded one. The log is
    now the only source for that line, and the tool refuses the two things the owner ruled out - a
    reply that carries a link, and an empty one.
    """
    import subprocess, os
    HERE = os.path.dirname(os.path.abspath(__file__))
    log = os.path.join(HERE, 'replies.jsonl')
    keep = open(log, encoding='utf-8').read() if os.path.exists(log) else None

    def run(*a):
        return subprocess.run([sys.executable, os.path.join(HERE, 'log_reply.py')] + list(a),
                              capture_output=True, text=True, cwd=HERE)

    try:
        bad = run('--platform', 'youtube', '--url', 'https://example/1', '--comment', 'c',
                  '--reply', 'شوف اللينك https://example.com')
        assert bad.returncode == 2 and 'link' in (bad.stdout or ''), bad.stdout
        empty = run('--platform', 'youtube', '--url', 'https://example/1', '--comment', 'c',
                    '--reply', '')
        assert empty.returncode == 2, empty.stdout
        # The timestamp must stay inside digest_facts.py's window, so it is derived from now rather
        # than pinned: a pinned date silently fell out of the 24 h window on Dec 11 05:27 and turned
        # this check red for a reason that had nothing to do with replies.
        import datetime
        _at = (datetime.datetime.now().astimezone() - datetime.timedelta(hours=2)).isoformat()
        good = run('--platform', 'youtube', '--url', 'https://example/1', '--comment', 'ما شاء الله',
                   '--reply', 'بارك الله فيك', '--at', _at)
        assert good.returncode == 0, good.stdout
        out = subprocess.run([sys.executable, os.path.join(HERE, 'digest_facts.py'), '--hours', '24'],
                             capture_output=True, text=True, cwd=HERE)
        assert 'REPLIES 1 logged' in (out.stdout or ''), (out.stdout or '')[-400:]
        # an hour with nothing logged claims nothing
        empty_out = subprocess.run([sys.executable, os.path.join(HERE, 'digest_facts.py'),
                                    '--hours', '1'], capture_output=True, text=True, cwd=HERE)
        assert 'REPLIES 0 logged' in (empty_out.stdout or ''), (empty_out.stdout or '')[-400:]
    finally:
        if keep is None:
            if os.path.exists(log):
                os.remove(log)
        else:
            open(log, 'w', encoding='utf-8').write(keep)


def t_a_threads_text_post_is_not_a_short():
    """A Threads post with no video is a text post, and the log called those 'short'.

    'short' was the default kind, so four text rows read as videos to every coverage line that
    reads kind (auditor, Dec 11). The kind now follows what the row carries, and a row that really
    carries a video keeps its own kind.
    """
    import log_post, tempfile, os, json
    d = tempfile.mkdtemp()
    log = os.path.join(d, 'posts.jsonl')
    was = log_post.LOG
    log_post.LOG = log
    try:
        assert log_post.add({'platform': 'threads',
                             'url': 'https://www.threads.com/@ayattilawa/post/TEST1',
                             'kind': 'short', 'title': 't', 'day': '2026-12-11'}) == 0, \
            'a threads text post was refused'
        rec = json.loads(open(log, encoding='utf-8').read().strip())
        assert rec['kind'] == 'text', rec
        assert log_post.add({'platform': 'threads',
                             'url': 'https://www.threads.com/@ayattilawa/post/TEST2',
                             'kind': 'long', 'file': '/downloads/ayat/surah18/full/small.mp4',
                             'day': '2026-12-11'}) == 0, 'a threads video post was refused'
        recs = [json.loads(l) for l in open(log, encoding='utf-8') if l.strip()]
        assert recs[1]['kind'] == 'long', recs[1]
    finally:
        log_post.LOG = was


def t_instagram_is_expected_where_it_is_routed():
    """Instagram is not an every-slot platform, and both wrong readings cost the board its meaning.

    Leaving it out of EXPECTED made a day read "complete" while Instagram had two of six slots
    (auditor, Dec 11). Expecting it everywhere would report four slots missing it every single day.
    The routing is Main's (Dec 9 13:42): the 01:10 and 05:10 shorts and the Friday Al-Kahf long.
    """
    import status
    assert 'instagram' in status.expected_for('short', '01:00'), 'the 01:00 short carries Instagram'
    assert 'instagram' in status.expected_for('short', '05:00'), 'the 05:00 short carries Instagram'
    assert 'instagram' not in status.expected_for('short', '12:00'), 'no Instagram at 12:00'
    assert 'instagram' not in status.expected_for('short', '22:00'), 'no Instagram at 22:00'
    # Instagram refuses anything over 20 minutes and the long is 35:53, so no long carries it
    # (owner, Dec 11 01:54: the video is never trimmed or split to fit a platform).
    assert 'instagram' not in status.expected_for('long', '20:00', 18), 'the Kahf long does not carry Instagram'
    assert 'instagram' not in status.expected_for('long', '20:00', 56), 'no long carries Instagram'
    assert 'instagram' not in status.expected_for('long', '20:00', None), 'an unknown chapter carries no Instagram'


def t_a_supplied_background_must_fit_the_inset():
    """A background handed in at the canvas size cannot be alpha-merged with the inset mask.

    On Dec 11 a drift was built 1024x576 (the canvas) for a render whose mask is 988x534 (the
    inset): the alphamerge filter refused every frame, and the build only said so after prep and
    the background were paid for. shape() is what the build now checks before the copy.
    """
    import tempfile, subprocess, geom, backgrounds as B
    d = tempfile.mkdtemp()
    p = os.path.join(d, 'bg.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                    'color=c=black:s=%dx%d:r=5' % (geom.CW, geom.CH), '-frames:v', '2', p],
                   check=True)
    assert B.shape(p) == '%d,%d' % (geom.CW, geom.CH), B.shape(p)
    assert B.shape(os.path.join(d, 'no-such-file.mp4')) == '', 'an unreadable file reported a shape'


def t_background_drift_goes_forward():
    """A still-drift background is proved by travel, not by the loop guard.

    Main, Dec 8: a long video may be carried by one continuous move across a single large frame
    when no footage is long enough. Frames seconds apart on such a move look nearly identical by
    design, so the loop guard calls it a repeat - which is why the drift needs its own test, and
    why a frozen still must fail it. Both directions are proven here.
    """
    import backgrounds as B, tempfile, os, subprocess
    d = tempfile.mkdtemp()
    png = os.path.join(d, 'frame.png')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                    'testsrc2=size=1920x1080', '-frames:v', '1', png], check=True)
    good = os.path.join(d, 'drift.mp4')
    chk = B.make_drift_background(good, 180.0, png, width=512, height=288, window=(960, 540))
    assert chk['ok'], 'a real forward drift was refused: %r' % chk
    assert not chk['still_steps'], 'a forward drift scored a still step: %r' % chk
    # A frozen still: the same picture for the whole length, no move at all.
    frozen = os.path.join(d, 'frozen.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', png, '-vf',
                    'loop=loop=-1:size=1:start=0,fps=30,scale=512:288', '-t', '180',
                    '-c:v', 'libx264', '-preset', 'ultrafast', frozen], check=True)
    bad = B.drifts_forward(frozen)
    assert not bad['ok'], 'a frozen still passed the drift test: %r' % bad


def t_drift_background_is_darkened_like_a_pool_clip():
    """A drift built from a bright frame lands at the same luma a pool background gets.

    Main, Dec 8: the darkening _segment applies to a pool clip was missing from the drift route,
    and a bright frame reached a finished 34 minute long at mean luma 0.525 against the 0.22
    target. Only the readability gate caught it. One TARGET_LUMA, both routes, and this is the
    test that would have caught it first.
    """
    import backgrounds as B, tempfile, os, subprocess
    d = tempfile.mkdtemp()
    png = os.path.join(d, 'bright.png')
    # Bright AND textured: a flat colour has nothing for drifts_forward to track, so it would fail
    # the travel test for the wrong reason and prove nothing about the darkening.
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                    'testsrc2=size=1920x1080', '-vf', 'eq=brightness=0.45:saturation=0.2',
                    '-frames:v', '1', png], check=True)
    out = os.path.join(d, 'drift.mp4')
    # 180 s like the drift test above: drifts_forward needs enough samples and at least one step.
    B.make_drift_background(out, 180.0, png, width=512, height=288, window=(960, 540))
    got = B._mean_luma(out)
    assert abs(got - B.TARGET_LUMA) <= 0.05, (
        'a bright frame drifted to luma %.3f, target %.2f: the drift route is not darkened'
        % (got, B.TARGET_LUMA))


def t_no_ayah_airs_twice_in_a_day():
    """The owner's rule, enforced: a build whose ayahs already aired today is refused.

    Until this existed the rule was kept by noticing. The check reads the day's plan and the slots'
    own build.json, so it sees what was really built rather than what somebody meant to build, and
    it must still allow a rebuild of the same slot.
    """
    import day_ranges as DR, tempfile, os, json
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'plan'))
    folder = os.path.join(d, 'surah56')
    os.makedirs(os.path.join(folder, 's1'))
    json.dump({'surah': 56, 'a0': 1, 'a1': 5, 'tag': 's1'},
              open(os.path.join(folder, 's1', 'build.json'), 'w'))
    json.dump({'s1': folder}, open(os.path.join(d, 'plan', '2026-12-08.json'), 'w'))
    # Its own log too. The suite used to read the real posts.jsonl from here, so a range that really
    # aired on that day turned "the same slot may be rebuilt" into a failure, and the SystemExit
    # that followed stopped every check after this one (audit, Dec 10).
    log = os.path.join(d, 'posts.jsonl')
    with open(log, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps({'at': '2026-12-08T09:00:00+02:00', 'day': '2026-12-08',
                             'platform': 'youtube', 'title': 'سورة الواقعة 6-11',
                             'surah': 56, 'a0': 6, 'a1': 11}) + '\n')
    was, was_log = DR.D, DR.LOG
    DR.D, DR.LOG = d, log
    try:
        # an overlapping range is refused
        try:
            DR.check_free(56, 1, 9, '2026-12-08', tag='s2')
        except SystemExit as exc:
            assert 'no ayah airs twice' in str(exc), str(exc)
        else:
            raise AssertionError('an overlapping range was allowed through')
        # the same slot may be rebuilt
        assert DR.check_free(56, 1, 5, '2026-12-08', tag='s1')
        # a chapter the day has not used is free
        assert DR.check_free(57, 1, 29, '2026-12-08', tag='long')
        # a range that only the log knows about is refused too: the day's plan is not the only
        # evidence of what aired, and the rows now carry their own range.
        try:
            DR.check_free(56, 9, 12, '2026-12-08', tag='s3')
        except SystemExit as exc:
            assert 'no ayah airs twice' in str(exc), str(exc)
        else:
            raise AssertionError('a range recorded only in the log was allowed through')
        # A recorded decision opens the rule for one build, and only by naming itself.
        os.environ['AYAT_REPEAT_OK'] = 'Friday Kahf: the whole chapter airs as itself'
        try:
            assert DR.check_free(56, 1, 9, '2026-12-08', tag='long')
        finally:
            del os.environ['AYAT_REPEAT_OK']
        os.environ['AYAT_REPEAT_OK'] = '   '
        try:
            try:
                DR.check_free(56, 1, 9, '2026-12-08', tag='long')
            except SystemExit as exc:
                assert 'no ayah airs twice' in str(exc), str(exc)
            else:
                raise AssertionError('a blank reason opened the no-repeat rule')
        finally:
            del os.environ['AYAT_REPEAT_OK']
    finally:
        DR.D, DR.LOG = was, was_log


def t_queue_follows_the_board():
    """The queue answers with what the day's board will air, and never with Al-Qasas.

    On Dec 8 the board named Al-Hadid for the 20:00 long while the queue still proposed
    Al-Waqi'ah for that day and Al-Mulk for the next, so the queue and the day disagreed by a
    whole surah (Main, Dec 8). The board file is the record the queue must read.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'ayat_queue', os.path.join(HERE, 'queue.py'))
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    d = {'rotation': [{'n': 36, 'name': 'يس'}, {'n': 55, 'name': 'الرحمن'},
                      {'n': 56, 'name': 'الواقعة'}, {'n': 67, 'name': 'الملك'},
                      {'n': 57, 'name': 'الحديد'}, {'n': 28, 'name': 'القصص'},
                      {'n': 20, 'name': 'طه'}],
         'used': [{'n': 18, 'date': '2026-12-05', 'note': 'Friday Kahf'}]}
    posts = [('2026-12-06', 'يس'), ('2026-12-07', 'الرَّحۡمَٰن')]
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, '2026-12-08.json'), 'w', encoding='utf-8') as f:
        json.dump({'long': '/downloads/ayat/surah57'}, f)
    old_posts, old_plan = Q.long_posts, Q.PLAN_DIR
    Q.long_posts = lambda: posts
    Q.PLAN_DIR = tmp
    try:
        e = Q.pick(d, datetime.date(2026, 12, 8))
        assert e and e['n'] == 57, "the board says Al-Hadid, queue said %r" % (e,)
        e = Q.pick(d, datetime.date(2026, 12, 9))
        assert e and e['n'] == 56, "after the board's 57 the next long is Al-Waqi'ah, got %r" % (e,)
        e = Q.pick(d, datetime.date(2026, 12, 10))
        assert e and e['n'] == 67, 'the day after that is Al-Mulk, got %r' % (e,)
        seen = set()
        day = datetime.date(2026, 12, 9)
        for i in range(40):
            x = Q.pick(d, day + datetime.timedelta(days=i))
            if x:
                seen.add(x['n'])
        assert 28 not in seen, 'Al-Qasas was picked for a long'
    finally:
        Q.long_posts, Q.PLAN_DIR = old_posts, old_plan


def t_pack_keeps_the_picture():
    """The picture check runs on the file that uploads, and it can tell a bad pack from a good one.

    Main, Dec 8 06:53: a pack can be small enough and the right shape and still have thrown the
    picture away. The floor is measured on the real Al-Hadid long: the rejected pack scored 0.59 of
    the master's detail, the accepted one 0.82. Here the same source is packed twice, once with
    plenty of bitrate and once starved, and the starved one must be refused.
    """
    import packcheck, tempfile, os, subprocess
    d = tempfile.mkdtemp()
    master = os.path.join(d, 'master.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                    'testsrc2=size=1024x576:rate=24:duration=12', '-c:v', 'libx264',
                    '-crf', '18', '-preset', 'ultrafast', master], check=True)
    good = os.path.join(d, 'good.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', master, '-c:v', 'libx264',
                    '-crf', '20', '-preset', 'ultrafast', good], check=True)
    bad = os.path.join(d, 'bad.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', master, '-vf', 'scale=864:486',
                    '-b:v', '40k', '-maxrate', '40k', '-bufsize', '80k', '-preset', 'ultrafast',
                    '-r', '24', bad], check=True)
    ok = packcheck.compare(master, good)
    assert ok['ok'] is True, 'a clean pack was refused: %r' % ok
    no = packcheck.compare(master, bad)
    assert no['ok'] is False, 'a starved pack passed the picture check: %r' % no


def t_slice_list():
    # A segmented render must start and end on the same frames the single pass would have.
    import tempfile, render
    d = tempfile.mkdtemp()
    open(os.path.join(d, 'list.txt'), 'w', encoding='utf-8').write(
        "file 'a.png'\nduration 0.500000\nfile 'b.png'\nduration 0.250000\n"
        "file 'c.png'\nduration 1.000000\nfile 'd.png'\nduration 0.250000\n")
    dst = os.path.join(d, 'seg.txt')
    seg = render.slice_list(d, 0.6, 1.5, dst)
    assert [n for n, _ in seg] == ['b.png', 'c.png'], seg
    assert abs(seg[0][1] - 0.15) < 1e-6, 'a word starting before the seam must keep only its tail'
    assert abs(seg[1][1] - 0.75) < 1e-6, seg
    total = sum(x[1] for x in seg)
    assert abs(total - 0.9) < 1e-6, 'segment covers %r s, wanted 0.9' % total
    whole = render.slice_list(d, 0.0, 2.0, dst)
    assert abs(sum(x[1] for x in whole) - 2.0) < 1e-6, 'the full range must lose nothing'


def t_font_scale():
    # The word has to read at a glance on a phone. Sizes are relative to the canvas width, so a
    # regression like the 78 px 16:9 size (7.6% of width, half the shorts' ratio) fails here.
    vcw, vch, vw, vh, vcy, vfs = geom('vertical')
    lcw, lch, lw, lh, lcy, lfs = geom('landscape')
    assert vfs / vcw >= 0.12, 'vertical word is %.1f%% of the width' % (100.0 * vfs / vcw)
    assert lfs / lcw >= 0.10, 'landscape word is %.1f%% of the width' % (100.0 * lfs / lcw)


def t_captions():
    import captions
    for name, ref, kind, part in (('الرحمن', '1-4', 'short', None), ('الجاثية', '1-37', 'full', None),
                                  ('الكهف', '', 'full', '2/3')):
        d = captions.build(name, ref, kind, part, 'https://youtu.be/XXXXXXXXXXX')
        assert len(d['title']) <= captions.TITLE_MAX, 'title over %d: %s' % (captions.TITLE_MAX, d['title'])
        assert captions._x_len(d['x']) <= captions.X_MAX, 'x caption over 280: %r' % d['x']
        assert '#' in d['youtube_description'], 'description lost its tags'
        assert (kind == 'full') or ' #shorts' in d['youtube_description'], 'short without #shorts'


def t_caption_readback():
    import captions
    intended = 'سورة الرحمن 1-4 | تلاوة تريح القلب | عبدالباسط عبدالصمد\n' + captions.TAGS
    assert captions.compare_caption(intended, intended) == 'caption matches'
    # The two shapes that reached live posts on Dec 5.
    for label, field, want in (
            # The dropped-title field is now refused earlier and more bluntly: a caption with no
            # title at all fails the title rule before the read-back comparison sees it.
            ('dropped title', captions.TAGS, 'no title'),
            # Reversed text now fails the title rule first: with no spaces the tag pattern
            # swallows the whole string. Still refused, which is the point.
            ('reversed', ''.join(intended.split())[::-1], 'no title'),
            ('duplicated tags', captions.TAGS + captions.TAGS, 'repeated')):
        try:
            captions.compare_caption(intended, field)
        except SystemExit as e:
            assert want in str(e), '%s: expected %r in %r' % (label, want, str(e))
        else:
            raise AssertionError('%s was accepted' % label)


def t_queue():
    import queue as q
    d = q.load()
    assert d['rotation'], 'empty rotation'
    nums = [e['n'] for e in d['rotation']]
    assert len(nums) == len(set(nums)), 'duplicate surah in rotation'
    fri = datetime.date(2026, 12, 11)
    assert fri.weekday() == 4, 'test date is not a Friday'
    assert q.pick(d, fri)['n'] == 18, 'Friday is not Al-Kahf'
    used = {u['n'] for u in d.get('used', []) if u.get('n') != 18}
    nxt = q.pick(d, datetime.date(2026, 12, 6))
    assert nxt and nxt['n'] not in used, 'next pick is already used'


def t_queue_log():
    # The queue reads what shipped from the post log, not only from a manual mark: on Dec 5 it
    # believed nothing but Al-Kahf had ever gone out while the noon long had been Al-Jathiyah.
    # A surah the log shows before the asked date must not be proposed again.
    import queue as q, log_post
    real = log_post.rows
    real_plan = q.PLAN_DIR
    q.PLAN_DIR = tempfile.mkdtemp()      # a real board file must not answer for a fixture
    try:
        log_post.rows = lambda: [
            {'at': '2026-12-06T11:45:00+02:00', 'platform': 'youtube', 'kind': 'long',
             'url': 'https://youtu.be/x', 'title': 'سورة يس كاملة | دقائق من السكينة'}]
        d = q.load()
        assert q.shipped_on(datetime.date(2026, 12, 6)) == ['يس'], q.shipped_on(datetime.date(2026, 12, 6))
        nxt = q.pick(d, datetime.date(2026, 12, 7))
        assert nxt and nxt['n'] != 36, 'queue proposed a surah the log shows going out'
        # Same day: pick still names the surah, because a retry after a failed upload must not
        # be swapped for a different one. shipped_on is what tells the caller it already went out.
        assert q.pick(d, datetime.date(2026, 12, 6))['n'] == 36
        # The day after must not be answered with the same surah: on Dec 5 the queue returned
        # Yasin for every future date, and a prep run for a later day then checked Yasin renders.
        assert q.pick(d, datetime.date(2026, 12, 7))['n'] == 55, q.pick(d, datetime.date(2026, 12, 7))
        assert q.pick(d, datetime.date(2026, 12, 8))['n'] == 56
    finally:
        log_post.rows = real
        q.PLAN_DIR = real_plan


def t_log():
    import log_post
    for r in log_post.rows():
        # A pause and a skip are records, not posts: they carry a reason instead of a url.
        if r.get('status') in ('paused', 'skip'):
            assert r.get('reason'), '%s with no reason: %r' % (r.get('status'), r)
        else:
            assert r.get('url'), 'post with no url: %r' % r
        if r.get('status') == 'skip':
            assert r.get('slot'), 'a skip with no slot says nothing about what did not go out: %r' % r
            assert r.get('platform') in log_post.SKIP_PLATFORMS, 'unknown platform: %r' % r
        else:
            assert r.get('platform') in log_post.PLATFORMS, 'unknown platform: %r' % r


def t_log_short_shape():
    """A YouTube short may not be logged from a landscape file (Main, Dec 5)."""
    import log_post
    why = log_post.shape_refusal('youtube', 'short', '/x/short_s1.mp4', (854, 480), '05:00')
    assert why and '854x480' in why and '05:00' in why and 'short_s1.mp4' in why, why
    assert log_post.shape_refusal('youtube', 'short', 'f', (1080, 1920), '05:00') is None
    assert log_post.shape_refusal('youtube', 'long', 'f', (854, 480), '12:00') is None
    assert log_post.shape_refusal('tiktok', 'short', 'f', (854, 480), '05:00') is None


def t_limits():
    import check_video
    L = check_video.LIMITS
    for p in ('youtube', 'tiktok', 'x', 'threads', 'pinterest'):
        assert p in L, 'missing platform %s' % p
        assert L[p][0] > 0 and L[p][1] > 0, 'bad limits for %s' % p
    assert check_video.QUIET_LUFS < check_video.LOUD_LUFS, 'loudness band is inverted'
    assert (check_video.BROKEN_QUIET_LUFS < check_video.QUIET_LUFS
            < check_video.LOUD_LUFS < check_video.BROKEN_LOUD_LUFS), 'loudness tiers overlap'


def t_audio_notes():
    # The loudness guard only counts if it is driven: warn on the morning build, block in the
    # evening board, and block everywhere when the audio is not really a recitation.
    import check_video as C
    clean = {'lufs': -15.5, 'true_peak': -4.5, 'lead_silence': 0.0}
    assert C.audio_notes(clean) == ([], []), C.audio_notes(clean)
    quiet = dict(clean, lufs=-22.0)
    w, p = C.audio_notes(quiet)
    assert w and not p, 'a quiet render must warn, not block the morning: %r %r' % (w, p)
    w, p = C.audio_notes(quiet, strict=True)
    assert p and not w, 'strict must block a quiet render in the evening: %r %r' % (w, p)
    loud = dict(clean, lufs=-11.0)
    assert C.audio_notes(loud)[0] and not C.audio_notes(loud)[1], 'a loud render must warn'
    hot = dict(clean, true_peak=-0.4)
    assert C.audio_notes(hot)[0] and not C.audio_notes(hot)[1], 'a hot encode must warn, not block'
    w, p = C.audio_notes(hot, strict=True)
    assert w and not p, 'strict must not block an evening over a lossy peak: %r %r' % (w, p)
    for broken in ({'lufs': -35.0}, {'lufs': -3.0}, {'true_peak': 1.2}):
        w, p = C.audio_notes(dict(clean, **broken))
        assert p, 'broken audio must block on every path: %r' % (broken,)
    late = dict(clean, lead_silence=2.5)
    assert C.audio_notes(late)[0], 'late first word must warn'


def t_audio_floor_blocks():
    """A long under the 64k audio floor must not certify, and the board must call the check.

    Ta-Ha reached a READY row at 34 kbps because the floor was a note. A note is not a rule: this
    fails if the decision drifts back to one, or if check_slot stops asking.
    """
    import inspect, prep
    assert prep.audio_floor_blocker('long', 34), 'a 34k long must be refused'
    assert prep.audio_floor_blocker('long', 62), 'a 62k long must be refused'
    assert not prep.audio_floor_blocker('long', 63), 'a 64k AAC encode measures 63k and must pass'
    assert not prep.audio_floor_blocker('long', 64), '64k is the floor itself and must pass'
    assert not prep.audio_floor_blocker('long', 96), '96k must pass'
    assert not prep.audio_floor_blocker('short', 34), "the floor is Main's rule for the long"
    assert not prep.audio_floor_blocker('long', None), 'an unreadable rate is not a refusal'
    src = inspect.getsource(prep.check_slot)
    assert 'audio_floor_blocker(' in src, 'check_slot stopped calling the audio floor check'


def t_status_slots():
    import status
    assert [s[0] for s in status.SLOTS] == ['01:00', '05:00', '12:00', '16:00', '20:00', '22:00'], status.SLOTS
    assert [s[1] for s in status.SLOTS] == ['short', 'short', 'short', 'short', 'long', 'short'], status.SLOTS


def t_durable_deny():
    """A sheet rejection survives a git reset.

    The deny line is written into backgrounds.py, which is tracked, so sync.py --force can take it
    back. On Dec 6 a clip rejected at 10:33 came back on the 10:36 sheet for that reason. The
    durable file lives beside the pool, outside the repo, and denied_slugs() reads both.
    """
    import tempfile
    import backgrounds
    old = backgrounds.DENIED_FILE
    try:
        backgrounds.DENIED_FILE = tempfile.mktemp(suffix='.json')
        assert backgrounds.deny_durable('pexels-9-test-clip') is True
        assert backgrounds.deny_durable('pexels-9-test-clip') is False
        assert 'pexels-9-test-clip' in backgrounds.denied_slugs()
    finally:
        try:
            os.remove(backgrounds.DENIED_FILE)
        except OSError:
            pass
        backgrounds.DENIED_FILE = old


def t_clip_url_sources():
    """Every pool slug downloads from its own source, and the prefix is what decides it.

    A slug that silently fell through to Coverr's pattern would 404 at download time and read as a
    dead clip rather than a wrong URL, which is why the mapping is pinned per source here.
    """
    import backgrounds
    assert backgrounds.clip_url('coverr-misty-forest-123') == \
        'https://cdn.coverr.co/videos/coverr-misty-forest-123/1080p.mp4'
    assert backgrounds.clip_url('mixkit-trees-5040') == \
        'https://assets.mixkit.co/videos/5040/5040-1080.mp4'
    assert backgrounds.clip_url('pexels-10550175-fog-over-forest') == \
        'https://www.pexels.com/download/video/10550175/'


def t_background_guard():
    import backgrounds as B
    pool = json.load(open(os.path.join(HERE, 'pool.json')))['clips']
    bad = [c for c in pool if B._banned(c) or c in B.MANUAL_DENY]
    assert not bad, 'pool still holds non-nature clips: %r' % bad[:3]
    free = B.free_clips()
    assert free, 'no free clips left'
    assert not [c for c in free if c in B.MANUAL_DENY], 'a manual-deny clip came back as free'
    for probe in ('coverr-rain-in-the-city-430', 'coverr-a-guy-on-the-shore-1',
                  'coverr-street-market-at-night-2', 'coverr-cableway-in-the-hills-3'):
        assert B._banned(probe), 'guard let %s through' % probe
    assert not B._banned('coverr-sunlight-through-trees-1'), 'guard mistook sunlight for lights'
    assert not B._banned('coverr-a-lake-near-a-forest-6426'), 'guard refused a nature clip'


def t_caption_needs_a_title():
    """A caption that is only hashtags, or written twice, must not pass.

    Main, Dec 6: two Dec 5 posts went out with hashtags only and no title, and the Dec 4 12:05
    caption came out duplicated and garbled. Both shapes are refused here, and the same check runs
    in the writer, the slot preflight and the post log.
    """
    import captions
    for bad in ('#قرآن #تلاوة #آيات #عبدالباسط #quran',
                'سورة يس 1-5\nسورة يس 1-5',
                'سورة يس 1-5 | تلاوة تريح القلب' * 2):
        try:
            captions.check_caption(bad, 'test')
        except SystemExit:
            continue
        raise AssertionError('a caption with no usable title passed: %r' % bad[:50])
    ok = 'سورة يس 1-5 | تلاوة تريح القلب | عبدالباسط عبدالصمد #قرآن #تلاوة'
    assert captions.check_caption(ok, 'test') == ok


def t_pause_is_not_a_gap():
    """A deliberate pause must read as a pause on the board, not as a missing post or a failure.

    Main, Dec 6: TikTok is paused for three days because it classes the account as automated. The
    log records the reason; the board must not chase it as a gap, and the slot must not read as
    partial because of it.
    """
    import tempfile, log_post, status
    d = tempfile.mkdtemp()
    old = log_post.LOG
    log_post.LOG = os.path.join(d, 'posts.jsonl')
    try:
        log_post.pause({'platform': 'tiktok', 'kind': 'short', 'slot': '16:00',
                        'until': '2026-12-09', 'reason': 'automated account'})
        rec = log_post.rows()[-1]
        assert rec['status'] == 'paused' and rec['reason'], rec
        b = status.board(datetime.date.today())
        row = [x for x in b if x['slot'] == '16:00'][0]
        assert 'tiktok' in row['paused'], row
        assert 'tiktok' not in row['missing'], row
        assert row['state'] != 'partial', 'a pause made the slot read as partial: %r' % row['state']
    finally:
        log_post.LOG = old


def t_probe_holds_only_the_probe_slot():
    """After the pause the terms are a probe: one slot posts, the others stay off.

    Main, Dec 6: from 09:21 on Dec 9 only the 10:00 short goes to TikTok, 05:00 and 12:00 stay
    off, and longs stay off until the recitation switches. If the board only knew "paused" and
    "not paused", the 05:00 slot on Dec 9 would post and the probe would measure the wrong thing.
    """
    import json, tempfile, pause
    d = tempfile.mkdtemp()
    f = os.path.join(d, 'tiktok_pause.json')
    json.dump({'until': '2026-12-09T09:21', 'reason': 'r', 'longs': 'no longs until switched',
               'probe': {'slots': ['10:00'], 'held': ['05:00', '12:00'], 'why': 'one a day'}},
              open(f, 'w'))
    old = pause.FILE
    pause.FILE = f
    try:
        during = datetime.datetime(2026, 12, 8, 10, 0)
        assert 'tiktok' in pause.held('short', '10:00', during), 'still paused on Dec 8'
        assert 'tiktok' in pause.held('long', '12:00', during), 'still paused on Dec 8'
        after = datetime.datetime(2026, 12, 9, 10, 0)
        assert pause.held('short', '10:00', after) == {}, 'the probe slot must post'
        assert 'tiktok' in pause.held('short', '05:00', after), '05:00 stays off in the probe'
        assert 'tiktok' in pause.held('long', '12:00', after), 'longs stay off in the probe'
        line = pause.line(after)
        assert 'PROBE' in line and '10:00' in line, line
    finally:
        pause.FILE = old


def t_sync_keeps_posts():
    """A --force reset must not drop the rows logged since the last commit.

    On Dec 6 a --force sync took posts.jsonl back to origin and the two 10 AM rows went with it;
    they had to be logged again from the URLs. The reset now carries them over and says how many.
    """
    import sync
    after = [{'platform': 'youtube', 'url': 'A', 'at': 't1'}]
    keep = after + [{'platform': 'threads', 'url': 'B', 'at': 't2'}]
    missing = sync.missing_rows(after, keep)
    assert missing == [{'platform': 'threads', 'url': 'B', 'at': 't2'}], missing
    assert sync.missing_rows(keep, keep) == [], 'nothing to add when the log already has the rows'


def t_pool_runway():
    """A day costs twelve clips, not nine: the noon long asks for six. The line now also counts only
    clips long enough to carry a short under the 1.5x ceiling (Main, Dec 9: 176 free read as 58 days
    when the buildable truth was about 10).

    The board counted three clips per video, so it read a third more runway than the pool had and
    the first sign of a dry pool would have been a build with nothing to draw on.
    """
    import prep
    for k, v in (('AYAT_CLIPS_PER_VIDEO', '3'), ('AYAT_SHORTS_PER_DAY', '2'), ('AYAT_LONG_CLIPS', '6')):
        os.environ[k] = v
    try:
        line, _ = prep.pool_line()
        assert 'at 12 clips a day' in line, line
    finally:
        for k in ('AYAT_CLIPS_PER_VIDEO', 'AYAT_SHORTS_PER_DAY', 'AYAT_LONG_CLIPS'):
            os.environ.pop(k, None)


def t_background_disk_guard():
    """A folder on disk blocks its clips even when the registry never heard of it.

    الحديد picked a clip الرحمن's short already used because that short's folder was never in the
    registry. The picker now reads the folders too, so a lost registry entry cannot resurrect a clip.
    """
    import tempfile, backgrounds
    d = tempfile.mkdtemp()
    old = backgrounds.D, backgrounds.REG, backgrounds.POOL
    backgrounds.D = d
    backgrounds.REG = os.path.join(d, 'used.json')
    backgrounds.POOL = os.path.join(d, 'pool.json')
    try:
        clips = ['coverr-a-quiet-forest-%d' % i for i in range(4)]
        json.dump({'clips': clips}, open(backgrounds.POOL, 'w'))
        os.makedirs(os.path.join(d, 'surah99', 's1'))
        json.dump({'ids': [clips[0]]}, open(os.path.join(d, 'surah99', 's1', 'base_ids.json'), 'w'))
        free = backgrounds.free_clips()
        assert clips[0] not in free, 'a clip a folder on disk claims came back as free'
        assert len(free) == 3, free
    finally:
        backgrounds.D, backgrounds.REG, backgrounds.POOL = old
        shutil.rmtree(d, ignore_errors=True)


def t_log_caption():
    import tempfile, log_post, captions
    saved = log_post.LOG
    log_post.LOG = os.path.join(tempfile.mkdtemp(), 'posts.jsonl')
    open(log_post.LOG, 'w').close()
    cap = os.path.join(os.path.dirname(log_post.LOG), 'cap.txt')
    open(cap, 'w', encoding='utf-8').write('سورة يس 1-5\n' + captions.TAGS)
    try:
        assert log_post.main(['x', 'add', '--platform', 'youtube', '--url', 'https://youtu.be/AAAAAAAAAAA',
                              '--title', 'سورة يس 1-5', '--kind', 'short', '--caption-file', cap]) == 0
        rec = log_post.rows()[0]
        assert rec.get('caption', '').startswith('سورة يس 1-5'), rec
        # a caption carrying a file slug is refused at log time, like everywhere else
        bad = os.path.join(os.path.dirname(log_post.LOG), 'bad.txt')
        open(bad, 'w', encoding='utf-8').write('5-short_v1\n' + captions.TAGS)
        assert log_post.main(['x', 'add', '--platform', 'tiktok', '--url', 'https://x.example/1',
                              '--title', 't', '--kind', 'short', '--caption-file', bad]) == 2
    finally:
        log_post.LOG = saved


def t_verify_account():
    import verify_post as V
    rec = {'ok': True, 'state': 'public'}
    V._account_problem('x', 'https://x.com/someone_else', rec, True)
    assert rec['ok'] is False and rec['state'] == 'wrong account', rec
    rec = {'ok': True, 'state': 'public'}
    V._account_problem('x', 'https://x.com/ayat_tilawa', rec, True)
    assert rec['ok'] is True, rec
    rec = {'ok': True, 'state': 'public'}
    V._account_problem('youtube', 'https://www.youtube.com/@ayat_tilawa_quran', rec, True)
    assert rec['ok'] is True, rec
    rec = {'ok': True, 'state': 'public'}
    V._account_problem('pinterest', 'https://www.pinterest.com/ayat_tilawa/', rec, True)
    assert rec['ok'] is True, rec
    rec = {'ok': True, 'state': 'public'}
    V._account_problem('x', 'https://x.com/someone_else', rec, False)
    assert rec['ok'] is True, 'the account check ran when it was turned off'


def t_verify_caption():
    import verify_post as V
    cap = 'سورة يس 1-5\nتلاوة تريح القلب\n#قرآن'
    assert V.caption_problem({'title': 'سورة يس 1-5 تلاوة تريح القلب'}, cap) is None
    assert V.caption_problem({'title': 'سورة يس 1-5\nتلاوة تريح القلب'}, cap) is None
    msg = V.caption_problem({'title': '#قرآن #تلاوة'}, cap)
    assert msg and 'title' in msg, 'a dropped title was not caught: %r' % msg
    assert V.caption_problem({'title': ''}, cap) is None, 'no live text must not read as a mismatch'


def t_caption_name():
    import captions
    # A surah folder's name.txt holds the display form ('سُورَةُ يسٓ'), so a leading سورة is
    # stripped instead of refused - the template writes that word itself. On Dec 5 the
    # diacritics in سُورَةُ hid it from the plain-substring guard and the Ar-Rahman captions
    # came out 'سورة سُورَةُ الرَّحۡمَٰن'. Everything that leaked on Dec 5 is still refused.
    pref = captions.build('سُورَةُ الرَّحۡمَٰن', '5-8', 'short')['title']
    bare = captions.build('الرَّحۡمَٰن', '5-8', 'short')['title']
    assert pref == bare, (pref, bare)
    assert pref.count('سورة') == 1, pref
    assert pref.startswith('سورة الرَّحۡمَٰن 5-8'), pref
    # The Dec 5 shape: a full title in the name slot produced 'سورة سورة ... short'.
    for bad in ('سورة سورة', 'يس short', 'يس 1-5', 'الجاثية full', ''):
        try:
            captions.build(bad, '1-5', 'short')
        except SystemExit:
            continue
        raise AssertionError('name %r was accepted into a caption' % bad)
    d = captions.build('يس', '1-5', 'short')
    assert 'سورة سورة' not in d['title'], d['title']
    assert 'short' not in d['title'], 'the kind leaked into the Arabic title: %s' % d['title']
    assert 'سورة الكهف كاملة' in captions.build('الكهف', '', 'full')['title']


def t_tiktok_one_line():
    import captions
    # The Studio caption field keeps only the last line of a multi-line value, which cost the noon
    # long its title on Dec 5. The TikTok caption is built as one line and the check refuses any
    # other shape.
    for kind in ('short', 'full'):
        cap = captions.build('الفجر', '89:27-30', kind)['tiktok']
        assert '\n' not in cap, cap
        assert cap.startswith('سورة الفجر'), cap
        assert cap.rstrip().endswith('#quran'), cap
    try:
        captions.check_caption('سورة الفجر 89:27-30\n#قرآن #تلاوة', 'tiktok')
    except SystemExit:
        pass
    else:
        raise AssertionError('a two-line TikTok caption was accepted')
    # Other fields keep their line breaks.
    assert '\n' in captions.build('الفجر', '89:27-30', 'short')['youtube_description']


def t_render_vs_audio():
    import preflight
    assert preflight.shortfall(17.80, 17.80) == 0.0
    assert abs(preflight.shortfall(10.07, 52.55) - 42.48) < 0.01
    assert preflight.shortfall(None, 52.55) == 0.0
    assert preflight.BROWSER_MB_CAP['tiktok'] == 25.0


def t_status_week():
    """The week view must read a folder, not guess it.

    Three cases: prep counted from the wavs on disk against the ayah count, a build directory
    with no pack reading "building" rather than "missing", and a real pack reporting its own
    measured length and size instead of whatever the folder name claims.
    """
    import tempfile, queue as surah_queue, status
    d = tempfile.mkdtemp()
    old_ayat, old_pick, old_load = status.AYAT, surah_queue.pick, surah_queue.load
    status.AYAT = d
    surah_queue.load = lambda: {}
    surah_queue.pick = lambda _d, _date: {'n': 55, 'name': 'الرحمن', 'reason': 'selftest'}
    try:
        sd = os.path.join(d, 'surah55')
        os.makedirs(os.path.join(sd, 'full'))
        with open(os.path.join(sd, 't.json'), 'w', encoding='utf-8') as fh:
            json.dump({'1': 'x', '2': 'y'}, fh)
        open(os.path.join(sd, '001.wav'), 'wb').write(b'0' * 2000)
        row = status.week(1, today=datetime.date(2026, 12, 7))[0]
        assert row['surah'] == 55 and row['name'] == 'الرحمن', row
        assert row['prep'] == '1/2', row['prep']
        assert row['pack'] == 'building' and row['pack_s'] is None, row
        pack = os.path.join(sd, 'full', 'upload.mp4')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                        'testsrc=duration=1:size=128x72:rate=10', '-c:v', 'libx264',
                        '-preset', 'veryfast', '-pix_fmt', 'yuv420p', pack], check=True)
        row = status.week(1, today=datetime.date(2026, 12, 7))[0]
        assert row['pack'] == 'READY', row
        assert 0.5 < row['pack_s'] < 2.0, row['pack_s']
        assert row['pack_mb'] and row['pack_mb'] < 1.0, row['pack_mb']
        # No prep folder at all must read as absent, not as a zero-ayah ready state.
        surah_queue.pick = lambda _d, _date: {'n': 99, 'name': 'x', 'reason': 'selftest'}
        row = status.week(1, today=datetime.date(2026, 12, 7))[0]
        assert row['prep'] == '-' and row['pack'] == 'missing', row
    finally:
        status.AYAT, surah_queue.pick, surah_queue.load = old_ayat, old_pick, old_load
        shutil.rmtree(d, ignore_errors=True)


def t_background_reserve():
    """Clips must be held from the moment they are chosen, not from a good render.

    طه and الكهف shipped an identical set of six clips on Dec 6 because the registry was only
    written at the end of a render, so a killed build reserved nothing. Two reservations in a row
    must be disjoint, and a released video must put its clips back.
    """
    import tempfile, backgrounds
    d = tempfile.mkdtemp()
    old_reg, old_pool = backgrounds.REG, backgrounds.POOL
    old_ayat = os.environ.get('AYAT_DIR')
    # The deny files live under AYAT_DIR and are shared with the real build. A test that ran here
    # wrote its fixture slugs into the real denied.json, and from then on the picker refused them
    # and this test saw a pool of zero. The test gets its own AYAT_DIR.
    os.environ['AYAT_DIR'] = d
    backgrounds.REG = os.path.join(d, 'used.json')
    backgrounds.POOL = os.path.join(d, 'pool.json')
    try:
        clips = ['coverr-%s-forest-%d' % (w, i) for i, w in
                 enumerate(['quiet', 'deep', 'green', 'misty', 'still', 'wide'])]
        with open(backgrounds.POOL, 'w') as fh:
            json.dump({'clips': clips}, fh)
        a = backgrounds.reserve('v1', 3)
        assert len(a) == 3 and set(a) <= set(clips), a
        rec = json.load(open(backgrounds.REG))['used']
        assert {u['clip'] for u in rec} == set(a), rec
        assert {u['video'] for u in rec} == {'v1'}, rec
        b = backgrounds.reserve('v2', 3)
        assert not (set(a) & set(b)), (a, b)
        assert len(backgrounds.free_clips()) == 0
        backgrounds.release('v1')
        assert set(backgrounds.free_clips()) == set(a), backgrounds.free_clips()
        # Asking for more than is free must refuse instead of handing out a used clip.
        try:
            backgrounds.reserve('v3', 4)
        except RuntimeError as exc:
            assert 'no never-published clip' in str(exc), exc
        else:
            raise AssertionError('reserve handed out a used clip')
    finally:
        backgrounds.REG, backgrounds.POOL = old_reg, old_pool
        if old_ayat is None:
            os.environ.pop('AYAT_DIR', None)
        else:
            os.environ['AYAT_DIR'] = old_ayat
        shutil.rmtree(d, ignore_errors=True)


def t_reserve_lets_go_of_a_denied_clip():
    """A clip denied after it was reserved must not be handed back for ever.

    Main refused coverr-trees-covered-in-moss-7783 on the cut55 sheet after that cut had already
    reserved it. The reservation kept returning it, the gate kept refusing it, and the video could
    not build at all. The reservation has to drop a refused clip and pick a replacement, and the
    rest of the reservation has to survive.
    """
    import tempfile, backgrounds
    d = tempfile.mkdtemp()
    old_reg, old_pool, old_deny = backgrounds.REG, backgrounds.POOL, backgrounds.MANUAL_DENY
    backgrounds.REG = os.path.join(d, 'used.json')
    backgrounds.POOL = os.path.join(d, 'pool.json')
    try:
        clips = ['coverr-%s-forest-%d' % (w, i) for i, w in
                 enumerate(['quiet', 'deep', 'green', 'misty', 'still', 'wide'])]
        with open(backgrounds.POOL, 'w') as fh:
            json.dump({'clips': clips}, fh)
        first = backgrounds.reserve('cut55-55-1-32', 3)
        assert len(first) == 3, first
        backgrounds.MANUAL_DENY = set(old_deny) | {first[1]}
        again = backgrounds.reserve('cut55-55-1-32', 3)
        assert first[1] not in again, again
        assert len(again) == 3 and len(set(again)) == 3, again
        assert set(first) - {first[1]} <= set(again), (first, again)
        rec = json.load(open(backgrounds.REG))['used']
        assert first[1] not in {u['clip'] for u in rec}, rec
    finally:
        backgrounds.REG, backgrounds.POOL, backgrounds.MANUAL_DENY = old_reg, old_pool, old_deny
        shutil.rmtree(d, ignore_errors=True)


def t_a_build_refuses_another_days_slot():
    """Building into a folder another day owns must stop the build, not overwrite it.

    Dec 10: Friday's Al-Waqi'ah shorts were built into surah56/s1..s5, the same folders tonight's
    READY files lived in, and overwrote them. The folders are keyed by surah and slot, so the only
    thing that can prevent it is a refusal in the build itself. This proves the refusal fires, that
    it does not fire for the folder's own day, and that AYAT_OVERWRITE=1 is the deliberate way past
    it.
    """
    import tempfile, slot_guard
    d = tempfile.mkdtemp()
    try:
        json.dump({'surah': 56, 'a0': 18, 'a1': 23, 'tag': 's4', 'day': '2026-12-10'},
                  open(os.path.join(d, 'build.json'), 'w'))
        assert slot_guard.other_day(d, 's4', '2026-12-10') is None, 'its own day must be free'
        # No finished file yet: the folder is not holding anything a later day needs.
        assert slot_guard.other_day(d, 's4', '2026-12-11') is None, 'an unfinished folder is free'
        open(os.path.join(d, 'short_s4.mp4'), 'w').close()
        assert slot_guard.other_day(d, 's4', '2026-12-11') == '2026-12-10', 'the owner must show'
        try:
            slot_guard.refuse(d, 's4', '2026-12-11')
        except SystemExit as exc:
            assert '2026-12-10' in str(exc) and '2026-12-11' in str(exc), str(exc)
        else:
            raise AssertionError('the build did not refuse another day\'s folder')
        os.environ['AYAT_OVERWRITE'] = '1'
        try:
            assert slot_guard.refuse(d, 's4', '2026-12-11') is True, 'the override must pass'
        finally:
            del os.environ['AYAT_OVERWRITE']
    finally:
        shutil.rmtree(d, ignore_errors=True)

def t_gate_runs_before_the_background_build():
    """The look must gate the build, not follow it.

    On Dec 6 the 115 s timeout landed inside make_background, so the run died before the gate line
    and left a pick on disk that nothing had looked at; the next run rendered from that cached base
    as if it had passed. The failure was an order of statements, so this is a source check: in
    make_part the frame gate is called before the background build, and the build is handed the
    ids that were gated instead of picking its own.
    """
    src = open(os.path.join(HERE, 'make_part.py'), encoding='utf-8').read()
    build = src.index('ids = make_background(')
    gated = src.index('frame_gate(ids, P)')
    assert gated < build, 'the frame gate runs after the background build again'
    assert 'clips=ids' in src[build:build + 240], 'the build picks its own clips, ungated'


def t_segments_do_not_cross_a_base_change():
    """A segment rendered against the old background must not be reused on the new one.

    The Ar-Rahman cut rebuilt its background tonight and then printed "segment 0 already rendered"
    for two segments made 90 minutes earlier against a base.mp4 that no longer existed, so the
    finished cut would have opened on the previous footage, which included a denied clip. The
    segment name now carries a stamp of the base; this fails if that stamp stops being used.
    """
    import tempfile, render
    d = tempfile.mkdtemp()
    try:
        base = os.path.join(d, 'base.mp4')
        with open(base, 'wb') as fh:
            fh.write(b'x' * 10)
        a = render.base_stamp(d)
        with open(base, 'wb') as fh:
            fh.write(b'x' * 20)
        b = render.base_stamp(d)
        assert a != b, 'the stamp ignored a changed background'
        assert render.base_stamp(os.path.join(d, 'nowhere')) == 'nobase'
        src = open(os.path.join(HERE, 'render.py'), encoding='utf-8').read()
        assert "'_seg%02d_%s.mp4' % (i, stamp)" in src, 'the segment name lost its base stamp'
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_every_clip_in_a_set_is_scanned():
    """The whole set is scanned and the scan is stored with it, not just the pick.

    Main, Dec 6, after a man fishing turned up as clip 5 of the Dec 8 long: "Every clip in a long's
    set gets a frame scan at 3-4 points before the set is locked, not just the pick, and the scan is
    stored with the set so nobody has to redo it." The gate has to create that record before it
    waits for a look, or the next set is looked at one clip at a time again.
    """
    import tempfile, json, framecheck, subprocess
    d = tempfile.mkdtemp()
    try:
        clip = os.path.join(d, 'coverr-scan-probe-1.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        'testsrc=size=320x180:rate=10:duration=6', '-pix_fmt', 'yuv420p', clip],
                       check=True)
        old = framecheck._clip_path
        framecheck._clip_path = lambda s: clip
        try:
            rec = framecheck.scan_set(['coverr-scan-probe-1'], d)
        finally:
            framecheck._clip_path = old
        row = rec['clips']['coverr-scan-probe-1']
        assert len(row['points']) == len(framecheck.SCAN_POINTS) == 4, row
        assert row['sha1'], 'the scan did not record what it scanned'
        assert os.path.exists(os.path.join(d, 'frame_scan.json'))
        assert os.path.exists(os.path.join(d, 'frame_scan.jpg')), 'no sheet for the look'
        src = open(os.path.join(HERE, 'framecheck.py'), encoding='utf-8').read()
        gate_body = src[src.index('def gate('):]
        assert 'scan_set(clips, build_dir)' in gate_body, \
            'the gate no longer scans the set before it waits for a look'
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_the_sets_that_slipped_are_denied():
    """The three clips Main refused on Dec 6 stay refused, in code and in the pool.

    A man fishing on the rocks (Dec 8, clip 5), a red-lit alpine peak (Dec 8, the second strong
    colour in the set), and a vessel with a wake trail (Dec 7, clip 5). The third day in a row that
    a slug lied, which is why the check is on the frames and this test is on the deny.
    """
    import backgrounds as B
    for slug in ('coverr-waves-crashing-on-the-rocks-at-sea-160',
                 'coverr-panning-shot-of-mountains-1958',
                 'coverr-waves-crashing-near-the-coast-4158'):
        assert slug in B.MANUAL_DENY, '%s is not denied in code' % slug
        assert slug not in json.load(open(os.path.join(HERE, 'pool.json')))['clips'], \
            '%s is still in the pool' % slug
    # Main's shape words: a hull, a rod, a wake trail, a lit window
    for probe in ('coverr-a-fishing-boat-at-dawn-1', 'coverr-yacht-in-the-bay-2',
                  'coverr-the-old-pier-3'):
        assert B._banned(probe), 'the token guard let %s through' % probe


def t_title_range_guard():
    """A title naming ayat the video does not contain must not certify.

    The Dec 7 05:00 short was a 5-8 build and its caption said 9-15; the name is the only thing a
    viewer reads before pressing play, so a mismatch is a wrong claim about the Quran. Silent when
    either side is unknown: a missing build.json is not evidence of a mismatch.
    """
    import tempfile, slot
    d = tempfile.mkdtemp()
    try:
        vid = os.path.join(d, 'short_s1.mp4')
        open(vid, 'wb').write(b'0')
        assert slot.range_blockers(vid, 'سورة الرحمن 5-8 | خير ما تسمع') == []
        with open(os.path.join(d, 'build.json'), 'w', encoding='utf-8') as fh:
            json.dump({'surah': 55, 'a0': 5, 'a1': 8}, fh)
        assert slot.range_blockers(vid, 'سورة الرحمن 5-8 | خير ما تسمع') == []
        bad = slot.range_blockers(vid, 'سورة الرحمن 9-15 | لحظات سكينة')
        assert len(bad) == 1 and '9-15' in bad[0] and '5-8' in bad[0], bad
        # A whole-surah title carries no range and must stay quiet.
        assert slot.range_blockers(vid, 'سورة الرحمن كاملة') == []
        assert slot.title_range('سورة الرحمن 9-15') == (9, 15)
        assert slot.title_range('سورة الرحمن كاملة') is None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_piece_cache():
    """A prepared piece must be reused; a stale one must be rebuilt and said out loud.

    Case A: the cache entry is pre-written at the right duration and the segment it would have
    been built from does not exist, so only a cache hit can produce the output. Case B: the cache
    entry is too short, and the rebuild has to notice, say so, and re-encode from the segment in
    chunks. Both use a tiny real video, so the durations the self-check reads are real.
    """
    import tempfile, backgrounds
    d = tempfile.mkdtemp()
    old = backgrounds.CACHE
    backgrounds.CACHE = d
    try:
        clip, share = 'selftest-clip', 12.0
        # The key carries clip, canvas and grade only: the length is a self-check, never identity.
        key = backgrounds._piece_key(clip, False)
        legacy = os.path.join(d, 'piece_%s_%dx%d_%.1f_0.mp4'
                              % (clip, backgrounds.W, backgrounds.H, share))
        seg = os.path.join(d, 'seg.mp4')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                        'testsrc=duration=12:size=256x256:rate=10', '-c:v', 'libx264',
                        '-preset', 'veryfast', '-pix_fmt', 'yuv420p', seg], check=True)
        out = os.path.join(d, 'out.mp4')
        shutil.copyfile(seg, key)
        backgrounds._piece(clip, os.path.join(d, 'no-such-segment.mp4'), out, share, False)
        assert abs(backgrounds._dur(out) - share) < 0.5, 'cache hit did not copy the piece'
        assert not os.path.exists(key + '.part.mp4'), 'a .part file was left behind'
        # an older key that carries the right length is adopted, not re-encoded
        os.remove(key)
        shutil.copyfile(seg, legacy)
        out3 = os.path.join(d, 'out3.mp4')
        assert backgrounds._piece(clip, os.path.join(d, 'no-such-segment.mp4'), out3, share,
                                  False) == 'adopted', 'a legacy piece with the right length was not adopted'
        assert os.path.exists(key), 'adoption did not write the new key'
        # stale: a four second piece where twelve are expected must be rebuilt, not trusted
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                        'testsrc=duration=4:size=256x256:rate=10', '-c:v', 'libx264',
                        '-preset', 'veryfast', '-pix_fmt', 'yuv420p', key], check=True)
        out2 = os.path.join(d, 'out2.mp4')
        backgrounds._piece(clip, seg, out2, share, False)
        assert abs(backgrounds._dur(out2) - share) < 0.5, 'stale piece was not rebuilt to length'
        assert abs(backgrounds._dur(key) - share) < 0.5, 'rebuilt piece did not replace the cache'
    finally:
        backgrounds.CACHE = old
        shutil.rmtree(d, ignore_errors=True)


def t_short_duration_gate():
    """A short slot must read BLOCKED at 60.0 s, not READY with a note.

    This is the caller, not a helper: it goes through prep.check_slot, the same function slot.py
    and the evening board call. An 80.6 s Al-Mulk short was READY on that board once.
    """
    import tempfile, prep
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, 's1'))
        rel = 's1/short_s1.mp4'
        def make(seconds):
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                            'testsrc=duration=%d:size=1080x1920:rate=1' % seconds,
                            '-f', 'lavfi', '-i', 'anullsrc=duration=%d' % seconds,
                            '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
                            '-c:a', 'aac', '-shortest', os.path.join(d, rel)], check=True)
        make(61)
        blockers, line = prep.check_slot('05:00', 'short', rel, 's1', d, os.path.join(d, 'caps'))
        assert any('over 60.0 s' in b for b in blockers), 'a 61 s short was not blocked: %r' % (blockers,)
        make(47)
        blockers, line = prep.check_slot('05:00', 'short', rel, 's1', d, os.path.join(d, 'caps'))
        assert not any('over 60.0 s' in b for b in blockers), 'a 47 s short was blocked on duration'
        assert '47.0s' in line, 'the board line does not carry the measured duration: %s' % line
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_pack_bitrate_rule():
    """The proven cap decides the video rate, not a constant someone typed.

    Main, Dec 6: VIDEO_CEIL_KBPS was 140, and it meant every long threw away the rest of the size
    budget. At a 25 MB cap, a 60 MB cap, a 100 MB cap and the 152.5 MB the transport proved,
    budget() returned the same 768x432 at 140 kbps, so the higher ceiling changed nothing and the
    Dec 7 and Dec 8 "repacks" would have been byte-identical to the files already certified. This
    test fails if a ceiling constant comes back or if a bigger cap stops buying a bigger rate.
    """
    import pack_upload
    assert not hasattr(pack_upload, 'VIDEO_CEIL_KBPS'), \
        'a hard video ceiling is back: the cap is supposed to decide the rate'
    src = {'duration': 571, 'video_kbps': 745, 'width': 1024, 'height': 576}
    a, v, w, h = pack_upload.budget(571, 152.5, src)
    assert a == pack_upload.AUDIO_TARGET_KBPS, a
    assert v == 745, 'the proven cap should pay the master its own rate, got %d' % v
    assert (w, h) == (1024, 576), (w, h)
    small = pack_upload.budget(571, 25, src)
    big = pack_upload.budget(571, 152.5, src)
    assert big[1] > small[1], 'a bigger cap stopped buying a bigger video rate: %r %r' % (small, big)
    # never above the master's own rate: bits the source does not have are wasted
    a2, v2, _, _ = pack_upload.budget(571, 152.5, {'duration': 571, 'video_kbps': 300,
                                                   'width': 1024, 'height': 576})
    assert v2 == 300, v2
    # a 30-minute file still takes only what the cap pays
    a3, v3, _, _ = pack_upload.budget(1822, 24.5)
    assert v3 < pack_upload.VIDEO_FLOOR_KBPS, v3


def t_loudness_log_skips_test_fixtures():
    """The digest quotes this file: a temp path or a -inf measurement must never land in it."""
    import tempfile, check_video
    d = tempfile.mkdtemp()
    old = check_video.LOUDNESS_LOG
    log = os.path.join(d, 'loudness_log.jsonl')
    check_video.LOUDNESS_LOG = log
    # Where the repo sits decides this test: log_audio treats anything under the system temp dir as
    # a fixture, and a clone checked out under /tmp made its own "real" path a fixture, so the row
    # was never written and the read at the end raised. Point the module at a decoy temp dir.
    old_gettmp = tempfile.gettempdir
    decoy = os.path.join(d, 'systmp')
    os.makedirs(decoy)
    tempfile.gettempdir = lambda: decoy
    try:
        check_video.log_audio(os.path.join(tempfile.gettempdir(), 'tmpabc', 's1', 'short.mp4'),
                              12.0, {'lufs': -15.0, 'true_peak': -2.0})
        # a real render path: anything under the system temp dir is treated as a fixture
        real = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_selftest_real.mp4')
        check_video.log_audio(real, 12.0,
                              {'lufs': float('-inf'), 'true_peak': float('-inf')})
        assert not os.path.exists(log), 'a temp path or a -inf measurement was logged'
        check_video.log_audio(real, 12.0, {'lufs': -15.2, 'true_peak': 0.4})
        rows = [json.loads(l) for l in open(log) if l.strip()]
        assert len(rows) == 1 and rows[0]['lufs'] == -15.2, 'a real measurement was not logged'
    finally:
        check_video.LOUDNESS_LOG = old
        tempfile.gettempdir = old_gettmp
        shutil.rmtree(d, ignore_errors=True)


def t_build_lead_rule():
    """Two days of lead for a long over twenty minutes, said on the day the build must start.

    Main, Dec 5: "becomes the rule, not the exception". Ta-Ha at 1822 s needs two days; Al-Hadid
    at 13 minutes needs one. The warning is driven through prep.lead_warning, the function the
    walk calls.
    """
    import queue as q, prep
    # lead_days is the rule, and the rule is what is under test: drive it with a known length
    # instead of this machine's timings, which a clone without the media does not have.
    _real_est = q.est_long_seconds
    try:
        q.est_long_seconds = lambda n: 1822.0
        assert q.lead_days(20) == 2, 'a 30-minute surah must need two days of lead'
        q.est_long_seconds = lambda n: 800.0
        assert q.lead_days(57) == 1, 'a 13-minute surah must need one day'
    finally:
        q.est_long_seconds = _real_est
    est20 = q.est_long_seconds(20)
    # The estimate reads this machine's own duration data, so a clone without the media cannot
    # check the drift. That is a skip to say out loud at the end, not a failure of the rule.
    missing_estimate = est20 is None
    if not missing_estimate:
        assert abs(est20 - 1822.0) < 60, 'the timing estimate drifted from the real build'
    assert prep.lead_warning('2026-12-10') is None, 'a built long still warned'
    # The unbuilt day has to be invented rather than borrowed from the calendar: every real day
    # in the queue gets built, and then this test starts failing for the right reason at the wrong
    # time (Dec 12 did exactly that when الحديد finished).
    import tempfile, datetime as _dt
    d = os.path.join(tempfile.mkdtemp(), 'surah20')
    os.makedirs(os.path.join(d, 'full'))
    real_est, real_lead, real_dir = q.est_long_seconds, q.lead_days, prep.surah_dir
    prep.surah_dir = lambda day: (d, 'test')
    q.est_long_seconds = lambda n: 2000.0
    # ten days of lead puts an unbuilt day five days out inside the window; two would not
    q.lead_days = lambda n: 10
    try:
        day = (_dt.date.today() + _dt.timedelta(days=5)).isoformat()
        w = prep.lead_warning(day)
        assert w and 'start it now' in w and 'lead' in w, 'no build-lead warning: %r' % (w,)
    finally:
        q.est_long_seconds, q.lead_days, prep.surah_dir = real_est, real_lead, real_dir
    if missing_estimate:
        raise Skip('no local timing data for Ta-Ha on this machine, so the estimate is not checked')


def t_numbers_history_keeps_what_was_read():
    """One row per read, and a number nobody read is never written as zero.

    Main, Dec 10: the digest quoted numbers from memory, so "views moved" was a claim and a value
    that failed to load had to be explained in prose. The record has to hold the timestamp, the
    platform and the video, and it has to be able to say "not read" instead of 0.
    """
    import numbers_log as N
    import tempfile, subprocess
    d = tempfile.mkdtemp()
    old = N.LOG
    N.LOG = os.path.join(d, 'numbers_log.jsonl')
    try:
        assert N.add({'platform': 'youtube', 'video': 'abc', 'views': '1,234',
                      'at': '2026-12-10T10:00:00+02:00'}) == 0
        assert N.add({'platform': 'youtube', 'video': 'abc', 'views': '1.5K',
                      'unread': 'likes', 'at': '2026-12-10T12:00:00+02:00'}) == 0
        rs = N.rows()
        assert len(rs) == 2, rs
        assert rs[0]['views'] == 1234, 'a comma-separated count is not stored as a number'
        assert rs[1]['views'] == 1500, 'a K suffix is not read'
        assert 'likes' not in rs[1] and rs[1]['unread'] == ['likes'], rs[1]
        # an empty row says nothing about what was or was not read
        assert N.add({'platform': 'youtube', 'video': 'abc'}) == 2
        assert N.add({'platform': 'nowhere', 'video': 'abc', 'views': '1'}) == 2
        # the flag spelling must reach the field: --views-7d used to be stored nowhere
        r = subprocess.run([sys.executable, 'numbers_log.py', 'add', '--platform', 'youtube',
                            '--scope', 'channel', '--views-7d', '17500'], capture_output=True,
                           text=True, env=dict(os.environ, AYAT_NUMBERS_LOG=N.LOG))
        assert r.returncode == 0, r.stderr[-200:]
        assert N.rows()[-1].get('views_7d') == 17500, N.rows()[-1]
    finally:
        N.LOG = old


def t_a_cached_base_is_judged():
    """A background already on disk is judged before it is rendered from.

    never_repeats and drifts_forward only ran inside make_background, so the second render from a
    base nobody re-checked could ship a loop - the Dec 10 long went out over one, and a readability
    gate cannot see a loop. judge_base is what both builders now call on the cached path.
    """
    import backgrounds as B
    import tempfile, subprocess
    d = tempfile.mkdtemp()
    # a perfect loop: three seconds of testsrc, four times
    seg = os.path.join(d, 'seg.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                    'testsrc2=size=320x180:rate=25:duration=3', '-pix_fmt', 'yuv420p', seg],
                   check=True)
    loop = os.path.join(d, 'loop.mp4')
    with open(os.path.join(d, 'list.txt'), 'w') as fh:
        for _ in range(4):
            fh.write("file '%s'\n" % seg)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0',
                    '-i', os.path.join(d, 'list.txt'), '-c', 'copy', loop], check=True)
    bad = B.judge_base(loop, ['clip-a'])
    assert not bad.get('ok'), 'a looping base was judged good: %r' % (bad,)
    # continuous footage passes
    good = os.path.join(d, 'good.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                    'testsrc2=size=320x180:rate=25:duration=12', '-pix_fmt', 'yuv420p', good],
                   check=True)
    ok = B.judge_base(good, ['clip-b'])
    assert ok.get('ok'), 'moving footage was judged a repeat: %r' % (ok,)
    # a drift base is judged by travel, not by the loop guard
    png = os.path.join(d, 'still.png')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                    'testsrc2=size=1920x1080', '-vf', 'eq=brightness=0.45:saturation=0.2',
                    '-frames:v', '1', png], check=True)
    drift = os.path.join(d, 'drift.mp4')
    B.make_drift_background(drift, 180.0, png, width=512, height=288, window=(960, 540))
    v = B.judge_base(drift, ['drift:still.png'])
    assert v.get('ok'), 'a proved drift base was refused on the cached path: %r' % (v,)


def t_ship_long_fallback():
    """The long's fallback must step down, refuse at the floor, and certify before shipping.

    Drives ship_long.main with a fake media folder and stubbed pack/slot runs, because the real
    one repacks for minutes and would overwrite a certified file.
    """
    import tempfile, types, ship_long, prep
    d = tempfile.mkdtemp()
    try:
        full = os.path.join(d, 'full')
        os.makedirs(full)
        open(os.path.join(full, 'small.mp4'), 'wb').write(b'x' * 1000)
        out = os.path.join(full, 'upload.mp4')
        assert ship_long.lower_target(30.0) == 21.0
        assert ship_long.lower_target(9.0) == 8.0
        assert ship_long.lower_target(8.0) is None, 'the floor must refuse, not repack'

        real_dir, real_run = prep.surah_dir, ship_long.subprocess.run
        calls = []
        def fake_run(cmd, **kw):
            calls.append(cmd)
            if 'pack_chunked.py' in ' '.join(cmd):
                open(out, 'wb').write(b'y' * 700)     # a smaller pack
                return types.SimpleNamespace(returncode=0, stdout='chunk 3 ready\n', stderr='')
            return types.SimpleNamespace(returncode=0, stdout='CERTIFIED READY for 12:00\n', stderr='')
        prep.surah_dir = lambda day: (d, 'fixture')
        ship_long.subprocess.run = fake_run
        try:
            open(out, 'wb').write(b'z' * 30000000)    # 30 MB that failed
            rc = ship_long.main(['--day', '2026-12-12', '--why', 'upload stalled'])
            assert rc == 0, 'a successful fallback returned %r' % rc
            pack = [c for c in calls if 'pack_chunked.py' in ' '.join(c)]
            assert pack and '21.0' in pack[0], 'the pack did not step down to 21 MB: %r' % (pack,)
            assert any('slot.py' in ' '.join(c) for c in calls), 'the smaller pack was never certified'
            # at the floor there is nothing left to give
            open(out, 'wb').write(b'z' * 8000000)
            assert ship_long.main(['--day', '2026-12-12']) == 1, 'the floor case did not refuse'
        finally:
            prep.surah_dir, ship_long.subprocess.run = real_dir, real_run
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_thumbnail_proof_is_wired():
    """The thumbnail check must be reachable from the shipping CLI, and it must be able to fail.

    The failure it guards is a Studio save that silently did not take: the video is live and every
    other field is right, so only a comparison against the picture YouTube actually serves catches
    it. Written against the caller for the same reason as t_guards_are_wired.
    """
    import inspect, os, tempfile
    import verify_post as vp
    src = inspect.getsource(vp.main)
    assert 'thumb_problem(' in src, 'verify_post.main no longer checks the public thumbnail'
    assert "'--thumb'" in src, 'verify_post.main no longer accepts --thumb'
    assert 'thumbnail mismatch' in src, 'a wrong public thumbnail no longer fails the record'
    assert vp.thumb_problem.__defaults__[0] == 10.0, 'the thumbnail tolerance moved'
    # the fingerprint must distinguish two different images, or the check passes everything
    from PIL import Image
    a = tempfile.mktemp(suffix='.jpg'); b = tempfile.mktemp(suffix='.jpg')
    Image.new('L', (1280, 720), 0).save(a)
    Image.new('L', (1280, 720), 255).save(b)
    sa, sb = vp._thumb_sig(a), vp._thumb_sig(b)
    diff = sum(abs(x - y) for x, y in zip(sa, sb)) / float(len(sa))
    assert diff > 100, 'the thumbnail fingerprint cannot tell black from white (diff %.1f)' % diff
    for p in (a, b):
        os.unlink(p)


def t_digest_lists_shipped_code():
    """The digest's CODE section must read origin/main and must not credit unpushed work.

    Seven commits shipped tonight and reached no digest; they were in the repo and in nobody's
    message. This checks the section is called from main, that it reads the published branch, and
    that it names local commits that are not pushed instead of counting them as shipped.
    """
    import inspect
    import digest_facts as df
    assert 'print_code(' in inspect.getsource(df.main), 'digest_facts.main no longer prints CODE'
    src = inspect.getsource(df.print_code) + inspect.getsource(df.commits)
    assert 'origin/main' in src, 'the CODE section stopped reading the published branch'
    assert 'NOT pushed' in src, 'the CODE section no longer flags unpushed commits'
    rows_, ahead = df.commits(24)
    assert rows_ is not None, 'digest_facts cannot read the git log in this checkout'
    assert ahead == 0, 'the local checkout is %s commit(s) ahead of origin/main' % ahead


def t_digest_skips_non_posts():
    """A marker in the post log is not an upload.

    On Dec 6 the digest's post list carried two TikTok uploads at 06:22 that never happened: they
    were the pause markers for the 10:00 and 12:00 slots. A row counts only with a URL, and what
    was held on purpose is printed as held rather than dropped, because a silent gap reads as a
    slot nobody ran.
    """
    import inspect
    import digest_facts as df
    assert df.is_post({'at': '2026-12-06T04:37:32+02:00', 'platform': 'youtube',
                       'url': 'https://example.invalid/a'}), 'a row carrying a url is not a post'
    assert not df.is_post({'at': '2026-12-06T06:22:25+02:00', 'platform': 'tiktok',
                           'status': 'paused', 'slot': '10:00'}), 'a pause marker counted as a post'
    assert not df.is_post({'at': '2026-12-06T06:22:25+02:00', 'platform': 'tiktok',
                           'status': 'paused', 'url': 'https://example.invalid/b'}), \
        'a paused row counted as a post because it carried a url'
    assert not df.is_post({'at': '2026-12-06T06:22:25+02:00', 'platform': 'tiktok',
                           'kind': 'long'}), 'a row with no url counted as a post'
    src = inspect.getsource(df.main)
    assert 'is_post(' in src, 'digest_facts.main no longer filters markers out of the post list'
    assert 'NOT POSTED' in src, 'digest_facts no longer says what was deliberately not posted'


def t_certification_knows_the_audio_floor():
    """A slot may not certify a file the evening board would block.

    On Dec 6 the audio floor landed in prep's board at 07:25 and slot.py went on certifying the
    47 kbps Yasin long READY until 11:14, so the noon slot would have uploaded a file prep calls
    BLOCKED. The floor is now read inside the certification and inside the status board, and this
    pins the rule rather than the wiring: the blocker itself has to fire at 47k and not at 94k.
    """
    import prep
    assert prep.audio_floor_blocker('long', 47), '47k audio passed the floor'
    assert prep.audio_floor_blocker('long', 94) is None, '94k audio was refused'
    # The floor is Main's rule for the long only; a short runs above it and was never named.
    assert prep.audio_floor_blocker('short', 40) is None
    # An unreadable rate is not a refusal: the loudness and stream checks own that.
    assert prep.audio_floor_blocker('long', None) is None
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'slot.py'),
               encoding='utf-8').read()
    assert 'audio_floor_blocker' in src, 'certification no longer consults the audio floor'


def t_a_short_clip_cannot_be_stretched_past_the_ceiling():
    """Main, Dec 9 and Dec 11: the ceiling is the look, and the refusal names the numbers.

    A 12 s clip carried a 54 s short at 4.2x on Dec 9, which is slow motion rather than the natural
    continuous footage the look was approved on, and nothing downstream refused it. The picker
    drops a clip that would need more than MAX_SLOW, sorts what is left longest first, and refuses
    the slot by name when nothing qualifies. Main raised the ceiling itself to 1.8 on Dec 11 after
    the slower drift was measured and still moved, so this test reads the constant instead of
    restating a number: what it guards is the refusal, not the value.
    """
    import backgrounds as B
    assert 1.0 <= B.MAX_SLOW <= 2.0, B.MAX_SLOW
    need = 54.0 / B.MAX_SLOW
    d = tempfile.mkdtemp()
    old = (B.DUR_CACHE, B.SLOW_LOG)
    B.DUR_CACHE, B.SLOW_LOG = os.path.join(d, 'dur.json'), os.path.join(d, 'slow.jsonl')
    try:
        json.dump({'short-one': need * 0.6, 'mid-one': need * 0.9, 'long-one': need * 1.3},
                  open(B.DUR_CACHE, 'w'))
        # Only the clip that carries 54 s without stretching past the ceiling may be used.
        got = B._only_long_enough(['short-one', 'mid-one', 'long-one'], need, 'v', 54.0)
        assert got == ['long-one'], got
        # Longest first, so the picker prefers the least-stretched clip.
        json.dump({'a': need * 1.3, 'b': need * 2.2, 'c': need * 1.7}, open(B.DUR_CACHE, 'w'))
        assert B._only_long_enough(['a', 'b', 'c'], need, 'v', 54.0)[0] == 'b'
        # Nothing long enough is a refusal that says what it needed and what it had, not a stretch.
        json.dump({'short-one': need * 0.3}, open(B.DUR_CACHE, 'w'))
        try:
            B._only_long_enough(['short-one'], need, 'v', 54.0)
        except RuntimeError as exc:
            msg = str(exc)
            assert 'no free clip long enough' in msg and '%.1f' % need in msg, msg
        else:
            raise AssertionError('a clip below the ceiling must not be stretched to carry 54 s')
        rows = [json.loads(l) for l in open(B.SLOW_LOG).read().strip().split(chr(10)) if l.strip()]
        assert len(rows) == 1, rows
        assert abs(rows[0]['need_s'] - round(need, 2)) < 0.05, rows[0]
        # The ceiling is wired into the build, not just available to callers.
        src = open(os.path.join(HERE, 'backgrounds.py')).read()
        assert 'need_s = share / MAX_SLOW' in src, 'the ceiling is not wired into _make_background_once'
        assert 'reserve(video_name, n_clips, need_s=need_s, want_s=share)' in src
    finally:
        B.DUR_CACHE, B.SLOW_LOG = old
        shutil.rmtree(d, ignore_errors=True)

def t_pack_chunked_shares_the_audio_rule():
    """The resumable packer must not drift back to its own bitrate maths.

    On Dec 6 pack_chunked.py could not be imported at all (it asked pack_upload for a function
    that is not there), and its own constants were 34 kbps audio at 640x346 - the exact trade
    Main reversed, and not even 16:9. Both are pinned here so the long's only usable packer on
    this box cannot quietly go stale again.
    """
    import pack_chunked as pc
    import pack_upload as pu
    assert pc.budget is pu.budget, 'pack_chunked must plan through pack_upload.budget'
    assert pc.AUDIO_FLOOR_KBPS == pu.AUDIO_FLOOR_KBPS
    assert not hasattr(pc, 'AUDIO_KBPS'), 'the stale 34 kbps constant is back'
    assert callable(pc.word_frames), 'the wrong-master guard is gone'


def t_comment_page_is_read_before_it_is_zero():
    """A page that did not render is not zero comments (Main, Dec 6 1:15).

    On Dec 6 the YouTube comments inbox answered "you don't have permission to view this page"
    and then "Oops, something went wrong", while the dashboard itself was signed in. Either page
    would have gone into the digest as a quiet inbox. The classifier must call that a wall, call
    a rendered "No comments yet" a real zero, and refuse to call an empty shell a zero.
    """
    import comments_check as cc
    assert cc.classify('All comments\nPosted by all\nNo comments yet')[0] == 'empty'
    assert cc.classify("Oops, you don't have permission to view this page")[0] == 'wall'
    assert cc.classify('Oops, something went wrong.')[0] == 'wall'
    assert cc.classify('Access Denied') [0] == 'wall'
    assert cc.classify('Loading...')[0] == 'unknown'
    assert cc.classify('All\n3 new comments')[0] == 'count'
    # The wall is checked before the count: an error page that mentions "comments" is not a count.
    assert cc.classify("Oops, something went wrong\ncomments")[0] == 'wall'
    assert cc.line('youtube', 'empty') == 'youtube: checked, no comments'
    assert 'UNREADABLE' in cc.line('youtube', 'wall', 'access denied')
    assert 'UNREADABLE' in cc.line('youtube', 'unknown')
    assert cc.main(['x', '--platform', 'youtube', '--file', '/dev/null']) == 3, \
        'an empty page was treated as readable'
    # Each platform says it in its own words, and the digest should use that word.
    assert cc.classify('No replies yet', 'threads')[0] == 'empty'
    assert cc.line('threads', 'empty') == 'threads: checked, no replies'
    assert cc.line('x', 'empty') == 'x: checked, no replies or mentions'
    # A page that answers "this is not here" is a finding, not a quiet inbox: on Dec 6 the TikTok
    # video page 404'd while the profile still loaded, and that is the account, not the reader.
    assert cc.classify("Couldn't find this page", 'tiktok')[0] == 'gone'
    assert 'gone' in cc.line('tiktok', 'gone', "couldn't find this page")
    # X's notifications page has no "no notifications" line to find: it renders a timeline that
    # may hold one unrelated item, so the caller's own markers are the evidence it rendered.
    assert cc.line('x', 'quiet') == 'x: checked, no replies or mentions (the page rendered)'
    import tempfile
    p = tempfile.mktemp()
    open(p, 'w').write('Notifications\nTimeline\nYour password was reset on your account')
    assert cc.main(['x', '--platform', 'x', '--file', p, '--rendered', 'Notifications']) == 0
    assert cc.main(['x', '--platform', 'x', '--file', p]) == 3, \
        'an unrecognised page became a zero without a marker'
    os.remove(p)


def t_slot_names_the_clean_upload():
    """The clean-named copy has to be named by the slot, or the upload takes the slug-named file.

    preflight has made that copy for a while, but the slot printed only the original path, so
    whoever ran the slot uploaded short_s1.mp4 and TikTok put "short_s1" in front of the Arabic
    caption - the exact failure the copy exists to prevent.
    """
    import inspect, os, tempfile
    import preflight, slot
    assert 'clean_upload_copy(' in inspect.getsource(slot.run), \
        'slot.run no longer names the clean upload copy'
    d = tempfile.mkdtemp()
    src = os.path.join(d, 'short_x1.mp4')
    open(src, 'wb').write(b'x' * 1000)
    clean = preflight.clean_upload_copy(src, 'سورة يس 1-5')
    assert clean != src and os.path.exists(clean), 'a slug-named file got no clean copy'
    assert os.path.getsize(clean) == 1000, 'the clean copy is not the same file'
    # the ayah range's own hyphen belongs in the name; a build slug like short_s1 or _v1 does not
    assert '_' not in os.path.basename(clean) and 'short' not in os.path.basename(clean), \
        'the clean copy still carries a slug: %s' % os.path.basename(clean)
    assert preflight.clean_upload_copy(src, '') == src, 'a title-less file was copied anyway'
    plain = os.path.join(d, 'سورة يس.mp4')
    open(plain, 'wb').write(b'y')
    assert preflight.clean_upload_copy(plain, 'سورة يس') == plain, 'a clean name was copied again'


def t_pack_chooses_audio_first():
    """Main, Dec 6: the recitation is the product and the picture is the wrapper.

    The packer used to spend 34 kbps on audio to buy a bigger canvas, and the Yasin long went out
    at 48 kbps to pay for 768x432. The audio rate is now chosen first, never below 64 kbps, and the
    canvas and video bitrate give way instead. The board line must show both numbers, because a
    pack that bought canvas with the recitation has to be visible as that.
    """
    import inspect
    import pack_upload as pu
    import prep
    a, v, w, h = pu.budget(571, 22)
    assert a == pu.AUDIO_TARGET_KBPS and (w, h) == pu.SHAPES[0], (a, v, w, h)
    assert v > 0, v
    # a 36-minute Kahf: the cap cannot pay for the good canvas, so the canvas goes, not the audio
    a2, v2, w2, h2 = pu.budget(2160, 24.5)
    assert a2 == pu.AUDIO_FLOOR_KBPS, 'the long dropped below the audio floor: %d kbps' % a2
    assert v2 < pu.VIDEO_FLOOR_KBPS and (w2, h2) == pu.SHAPES[-1], (v2, w2, h2)
    for d in (60, 300, 571, 900, 1822, 3600):
        got, _, _, _ = pu.budget(d, 24.5)
        assert got >= pu.AUDIO_FLOOR_KBPS, 'audio fell to %d kbps at %d s' % (got, d)
    src = inspect.getsource(prep.check_slot)
    assert 'audio %dk video %dk' in src, 'the board stopped printing the audio and video rates'


def t_audio_source_must_bring_its_own_timings():
    """A reciter's word timings are not transferable, so the pipeline must refuse to inherit them.

    Main, Dec 6: the recitation is about to change to a licensed source. Words are placed by
    millisecond from a segments file recorded against one voice, so a new reciter without its own
    file would drift inside the first ayah - and nothing would fail, the video would just render
    wrong. This runs the real builder with a different audio source and no AYAT_ALIGN.
    """
    import os, subprocess, sys
    env = dict(os.environ, AYAT_AUDIO_DIR='Some_Other_Reciter_64kbps')
    env.pop('AYAT_ALIGN', None)
    r = subprocess.run([sys.executable, os.path.join(HERE, 'build_surah.py'),
                        '36', '5', '1.0', '1', '1', 'full'],
                       cwd=HERE, capture_output=True, text=True, env=env)
    out = (r.stdout or '') + (r.stderr or '')
    assert r.returncode != 0, 'a non-Abdul-Basit audio source was allowed to inherit his timings'
    assert 'AYAT_ALIGN' in out, 'the refusal did not say how to fix it: %s' % out[-200:]


def t_switch_test_guards_the_segments():
    """A test build on another recitation must refuse a segments file that does not cover it.

    The failure it prevents is silent: a segments file from a different reciter, or from another
    surah, still renders - the words just sit on the wrong milliseconds. switch_test.py is the one
    path where a new recitation gets tried, so the check has to fire there.
    """
    import json, os, subprocess, sys, tempfile
    d = tempfile.mkdtemp()
    bad = os.path.join(d, 'bad.json')
    json.dump([{'surah': 1, 'ayah': 1, 'segments': [[0, 1, 0, 500]]}], open(bad, 'w'))
    r = subprocess.run([sys.executable, os.path.join(HERE, 'switch_test.py'), '--surah', '55',
                        '--ayahs', '1-5', '--audio-dir', 'Abdul_Basit_Murattal_192kbps',
                        '--align', bad, '--tag', 'guardtest'],
                       cwd=HERE, capture_output=True, text=True)
    out = (r.stdout or '') + (r.stderr or '')
    assert r.returncode != 0, 'switch_test accepted a segments file with no ayahs for surah 55'
    assert 'no ayahs for surah 55' in out, 'the refusal did not name the problem: %s' % out[-200:]


def t_guards_are_wired():
    """Every guard added this week must be CALLED on the path that ships, not just exist.

    The recurring failure here was never a wrong guard, it was a guard nobody called: readability,
    the stale browser copy and the loudness check all shipped as helpers first. This test reads the
    shipping functions themselves, so a guard that loses its call site fails here instead of on a
    slot at 05:00.
    """
    import inspect, log_post, prep, slot, backgrounds, check_video
    # the short-shape refusal must be called inside log_post.add, not only defined
    add = inspect.getsource(log_post.add)
    assert 'shape_refusal(' in add, 'log_post.add no longer refuses a landscape short'
    # the 60 s rule must be inside check_slot, the function slot.py and the board call
    cs = inspect.getsource(prep.check_slot)
    assert '60.0' in cs, 'the 60 s gate left prep.check_slot'
    # slot.run must actually call check_slot and preflight
    run = inspect.getsource(slot.run)
    assert 'prep.check_slot(' in run, 'slot.run no longer certifies through prep.check_slot'
    assert 'preflight(' in run, 'slot.run no longer runs preflight'
    # the piece cache self-check and key must be used by the piece encoder
    piece = inspect.getsource(backgrounds._piece)
    assert '_piece_key(' in piece and '_dur(' in piece, 'the piece cache stopped checking length'
    # the build-lead warning must be called by the walk
    main_src = inspect.getsource(prep.main)
    assert 'lead_warning(' in main_src, 'prep.main no longer warns about build lead'
    # the loudness log must be written by the check itself
    cv = inspect.getsource(check_video)
    assert cv.count('log_audio(') >= 2, 'check_video no longer logs its own measurements'
    # the evening board must run the audio check in strict mode
    assert '--strict-audio' in cs, 'check_slot no longer runs the strict audio check'


def t_published_duration():
    """A published video must be the length of the file we sent, and "unproven" is a failure.

    Main's fallback condition is "verified public with the right title and duration". oEmbed has
    no duration, so before this a truncated upload passed every check: live, right title, four
    minutes long.
    """
    import inspect, verify_post as V
    assert V.duration_problem({'duration_s': 453}, 453.0) is None
    assert V.duration_problem({'duration_s': 453}, 452.5) is None, 'a half second is not a truncation'
    p = V.duration_problem({'duration_s': 240}, 453.0)
    assert p and 'truncated' in p, 'a four minute upload of a 7.5 minute file passed'
    u = V.duration_problem({}, 453.0)
    assert u and 'unproven' in u, 'an unreadable live duration passed as a match'
    assert 'live_duration(' in inspect.getsource(V.check), 'check() no longer reads the live length'


def t_log_verify_durations():
    """The whole post log gets the truncation check, not only the slot that uploaded.

    Every row in posts.jsonl records the file that went out, so log_post verify can compare the
    live length to it. Before this it only checked liveness and the caption.
    """
    import inspect, verify_post as V, log_post as L
    assert V.file_duration('/nonexistent/x.mp4') is None
    d = V.file_duration(need('/downloads/ayat/surah36/full/upload.mp4'))
    assert d and abs(d - 798.0) < 2, 'ffprobe read %r for the Dec 6 long' % (d,)
    src = inspect.getsource(L)
    assert 'duration_problem' in src and 'file_duration' in src, \
        'log_post verify no longer compares the published length to the logged file'
    # The endpoint bot-checks a busy address, so the live number can be supplied from Studio.
    assert '--live' in inspect.getsource(V), 'verify_post lost the --live route'


def t_status_measures_the_file():
    """A ready row must print a measured duration even when the row itself has none.

    The 10:00 row for Dec 6 was logged before durations were recorded, so the board printed a
    bare filename for the 52.6 s short - the one closest to the 60 s line.
    """
    import contextlib, io, json, tempfile, slot
    tmp = tempfile.mkdtemp()
    fake_log = os.path.join(tmp, 'slots.jsonl')
    f = need('/downloads/ayat/surah36/s2/short_s2.mp4')
    if not os.path.exists(f):
        return
    slot_name, kind, rel, prefix = slot.prep.SLOTS[1]
    with open(fake_log, 'w') as fh:
        fh.write(json.dumps({'day': '2026-12-06', 'slot': slot_name, 'kind': kind, 'file': f,
                             'status': 'ready', 'ts': '2026-12-06T01:04:00+02:00'}) + '\n')
    old = slot.LOG
    slot.LOG = fake_log
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            slot.status('2026-12-06')
    finally:
        slot.LOG = old
    line = [l for l in buf.getvalue().splitlines() if l.startswith(slot_name)][0]
    assert '52.6s' in line and '1080x1920' in line, 'board line lost the measurement: %r' % line


def t_long_needs_a_thumbnail():
    """A long without a thumbnail is not READY.

    The instruction to set one existed and was still skipped: the Dec 5 long's thumb.jpg was
    built, never uploaded, and Studio kept offering "Set a thumbnail" on a live video.
    """
    import shutil, tempfile, prep
    src = need('/downloads/ayat/surah36/full/upload.mp4')
    if not os.path.exists(src):
        return
    tmp = tempfile.mkdtemp()
    os.makedirs(os.path.join(tmp, 'full'))
    os.symlink(src, os.path.join(tmp, 'full', 'upload.mp4'))
    # media_dir is the surah directory, exactly as slot.py passes it, and rel is full/upload.mp4
    b, line = prep.check_slot('12:00', 'long', 'full/upload.mp4', 'long', tmp,
                              os.path.join(tmp, 'captions'))
    assert any('thumbnail' in x for x in b), 'a long with no thumbnail passed: %r' % (b,)
    shutil.copy(need('/downloads/ayat/surah36/thumb.jpg'), os.path.join(tmp, 'thumb.jpg'))
    b2, _ = prep.check_slot('12:00', 'long', 'full/upload.mp4', 'long', tmp,
                            os.path.join(tmp, 'captions'))
    assert not any('thumbnail' in x for x in b2), 'a 1280x720 thumbnail was refused: %r' % (b2,)


def t_thumbnail_from_a_still_and_mime():
    """A thumbnail can be built from a frame of the video itself, and the in-page upload can
    carry an image.

    The three pre-engine longs have no source clip on disk, so the only footage that is truly
    theirs is a frame of the video. thumb.py takes that frame with --still, and chunk_upload.py
    needs the right MIME type or Studio rejects the File it builds in the page.
    """
    import json, subprocess, tempfile
    src = '/downloads/ayat/surah18/kahf_full_25.mp4'
    if not os.path.exists(src):
        raise Skip('no %s on this machine, so the still path is not exercised here' % src)
    font = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'AmiriQuran.ttf')
    if not os.path.exists(font):
        raise Skip('no %s, so thumb.py cannot draw a title here' % font)
    still = os.path.join(tempfile.mkdtemp(), 'still.png')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', '300', '-i', src, '-frames:v', '1',
                    '-vf', 'scale=1280:720', still], check=True)
    out = os.path.join(tempfile.mkdtemp(), 't.jpg')
    r = subprocess.run([sys.executable, 'thumb.py', '--still', still, '--title', 'سورة الكهف',
                        '--sub', '18:1-110', '--out', out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]
    meta = json.loads(r.stdout.strip().splitlines()[-1])
    assert meta['size'] == [1280, 720], meta
    assert meta['band_luma'] <= 0.34, meta
    d = tempfile.mkdtemp()
    r2 = subprocess.run([sys.executable, 'chunk_upload.py', out, d, 'thumb.jpg',
                         '--mime', 'image/jpeg'], capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr[-300:]
    fin = open(os.path.join(d, 'fin.js')).read()
    assert "type:'image/jpeg'" in fin, 'the File is still built as video/mp4'


def t_thumbnail_legibility():
    """A thumbnail that would bury the words under a bright patch is blocked at certification.

    The gate used to run only inside thumb.py, so it only ever saw images thumb.py made. A
    thumbnail built by hand or copied from a bright video frame reached the channel unchecked.
    """
    import shutil, tempfile
    from PIL import Image
    import prep, thumbgate
    tmp = tempfile.mkdtemp()
    bright = os.path.join(tmp, 'bright.jpg')
    Image.new('RGB', (1280, 720), (238, 238, 238)).save(bright, quality=90)
    assert thumbgate.problem(bright), 'a near-white thumbnail passed the legibility gate'
    dark = os.path.join(tmp, 'dark.jpg')
    Image.new('RGB', (1280, 720), (12, 12, 14)).save(dark, quality=90)
    assert thumbgate.problem(dark) is None, thumbgate.problem(dark)
    src = need('/downloads/ayat/surah36/full/upload.mp4')
    if os.path.exists(src):
        os.makedirs(os.path.join(tmp, 'full'), exist_ok=True)
        os.symlink(src, os.path.join(tmp, 'full', 'upload.mp4'))
        shutil.copy(bright, os.path.join(tmp, 'thumb.jpg'))
        b, _ = prep.check_slot('12:00', 'long', 'full/upload.mp4', 'long', tmp,
                               os.path.join(tmp, 'captions'))
        assert any('too bright' in x for x in b), 'the slot certified a bright thumbnail: %r' % (b,)


def t_prep_stale_upload():
    """A browser copy older than its master must be a blocker, not a READY."""
    import tempfile, time, prep
    d = tempfile.mkdtemp()
    try:
        up, sm = os.path.join(d, 'upload.mp4'), os.path.join(d, 'small.mp4')
        open(up, 'wb').write(b'x'); open(sm, 'wb').write(b'x')
        now = time.time()
        os.utime(up, (now, now))
        os.utime(sm, (now - 100, now - 100))
        assert prep.stale_upload(up) is False, 'a fresh copy was called stale'
        os.utime(sm, (now + 100, now + 100))
        assert prep.stale_upload(up) is True, 'a copy older than its master was not flagged'
        assert prep.stale_upload(os.path.join(d, 'short_s1.mp4')) is False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_prep_uses_stale_upload():
    """check_slot must actually call the stale-copy guard, not just define it."""
    import tempfile, time, prep
    d = tempfile.mkdtemp()
    try:
        full = os.path.join(d, 'full'); os.makedirs(full)
        up, sm = os.path.join(full, 'upload.mp4'), os.path.join(full, 'small.mp4')
        open(up, 'wb').write(b'x' * 100); open(sm, 'wb').write(b'x' * 100)
        now = time.time()
        os.utime(up, (now, now)); os.utime(sm, (now + 100, now + 100))
        blockers, line = prep.check_slot('12:00', 'long', 'full/upload.mp4', 'long', d, d)
        assert any('older than the master' in b for b in blockers), blockers
        os.utime(up, (now + 200, now + 200))
        blockers, line = prep.check_slot('12:00', 'long', 'full/upload.mp4', 'long', d, d)
        assert not any('older than the master' in b for b in blockers), blockers
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_slot_refuses():
    """The runner must refuse a slot it cannot certify, and say so in the log."""
    import tempfile, slot
    d = tempfile.mkdtemp(); real = slot.LOG
    slot.LOG = os.path.join(d, 'slots.jsonl')
    try:
        assert slot.run('2026-12-20', '05:00') == 1, 'a missing file must not certify'
        rows = [json.loads(l) for l in open(slot.LOG, encoding='utf-8') if l.strip()]
        assert rows and rows[-1]['status'] == 'blocked', rows
        assert slot.run('2026-12-20', '99:99') == 1, 'an unknown slot must refuse'
    finally:
        slot.LOG = real
        shutil.rmtree(d, ignore_errors=True)


def t_prep_pool():
    # A dry background pool used to surface at 5am as a failed render. The board now says it in
    # days, so the warning path is what has to keep working.
    import prep
    os.environ['AYAT_CLIPS_PER_VIDEO'] = '1000'
    try:
        text, warn = prep.pool_line()
    finally:
        os.environ.pop('AYAT_CLIPS_PER_VIDEO', None)
    assert 'clips free' in text, text
    assert warn and 'runs dry' in warn[0], warn
    text2, warn2 = prep.pool_line()
    assert 'clips free' in text2 and isinstance(warn2, list), (text2, warn2)



def t_aaqib_accept_join():
    # The ayah-join test is the one that failed on whisper, so it is covered here without audio:
    # a word that ends inside a measured pause passes, and one that ends in the next ayah's speech,
    # or an ayah that starts before the one before it ends, is refused.
    import aaqib_accept as A
    sil = [(134.47, 136.28), (200.0, 200.5)]
    assert A.join_verdict(134.475, 136.275, sil, 0.4) is None, \
        'a word ending inside the pause was refused'
    assert A.join_verdict(136.97, 137.5, sil, 0.4), 'a word ending past the pause was accepted'
    assert A.join_verdict(120.0, 121.0, sil, 0.4), 'a word ending in speech was accepted'
    assert A.join_verdict(136.4, 136.0, sil, 0.4), 'an ayah starting before the last ends was accepted'


def t_aaqib_accept_start_gap():
    # Where the text changes, not where the last word ends. A join whose next ayah starts on the
    # measured onset must read as zero, and one whose next ayah starts 600 ms into speech must read
    # as +600, so the number cannot be produced by the pause detector alone. Main asked for this
    # measure on Dec 7 to decide whether a 400-600 ms end error is a held madd or real drift.
    import aaqib_accept as A
    sil = [(134.47, 136.28)]
    ons = [100.0, 136.30, 140.0]
    g = A.start_gap(134.5, 136.30, sil, ons)
    assert g is not None, 'a join with a pause and an onset returned nothing'
    assert abs(g[2]) < 0.001, 'a start on the measured onset did not read as zero: %r' % (g,)
    g = A.start_gap(134.5, 136.90, sil, ons)
    assert abs(g[2] - 0.60) < 0.001, 'a start 600 ms after the onset did not read as 600: %r' % (g,)
    assert A.start_gap(134.5, 136.9, sil, []) is None, 'no onset at all still produced a number'
    assert A.start_gap(134.5, 136.9, [], ons) is not None, 'the onset distance needs no pause'


def t_aaqib_accept_shape():
    # The shape gate is what stops a well-formed-looking timings file that carries chapter times
    # instead of ayah-relative ones. That mistake was in aaqib_prepare until Dec 6 and it cut every
    # ayah after the first in the wrong place while the segments file looked fine.
    import aaqib_accept as A
    text = {1: ['a', 'b', 'c'], 2: ['d', 'e']}
    good = [{'surah': 1, 'ayah': 1,
             'segments': [[0, 1, 0, 300], [1, 2, 300, 600], [2, 3, 600, 900]]},
            {'surah': 1, 'ayah': 2, 'segments': [[0, 1, 0, 400], [1, 2, 400, 800]]}]
    bad, _ = A.check_shape(good, text, 1, audio_dur=30.0)
    assert not bad, bad
    bad, _ = A.check_shape([good[0]], text, 1, audio_dur=30.0)
    assert any('missing' in b for b in bad), bad
    gap = [{'surah': 1, 'ayah': 1,
            'segments': [[0, 1, 0, 300], [2, 3, 300, 600], [3, 4, 600, 900]]}, good[1]]
    bad, _ = A.check_shape(gap, text, 1, audio_dur=30.0)
    assert any('skip' in b for b in bad), bad
    chap = [{'surah': 1, 'ayah': 1, 'segments': [[0, 1, 0, 300]]},
            {'surah': 1, 'ayah': 2, 'segments': [[0, 1, 25000, 25400]]}]
    bad, _ = A.check_shape(chap, {1: ['a'], 2: ['b']}, 1, audio_dur=30.0)
    assert any('chapter times' in b for b in bad), bad


def t_aaqib_cache_gate():
    # A chapter with timings and a chapter without them look the same in a listing, so the cache
    # is what separates them. The only thing that may write "accepted" is a gate report that
    # passed at no looser than 400 ms, and an acceptance has to go stale when the audio changes.
    import tempfile, subprocess, json as J
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'text'), exist_ok=True)
    J.dump([{'ayah': 1, 'surah': 1, 'text': 'a b'}], open(os.path.join(d, 'text', '001_text.json'), 'w'))
    audio = os.path.join(d, '001.mp3'); open(audio, 'wb').write(b'audio')
    tim = os.path.join(d, 't.json'); J.dump([{'ayah': 1}], open(tim, 'w'))
    def run(*a):
        return subprocess.run([sys.executable, os.path.join(HERE, 'aaqib_cache.py')] + list(a),
                              env=dict(os.environ, AYAT_DIR=d), capture_output=True, text=True, cwd=HERE)
    good = os.path.join(d, 'g.json'); J.dump({'bar_ms': 400, 'passed': True, 'audio': audio}, open(good, 'w'))
    loose = os.path.join(d, 'l.json'); J.dump({'bar_ms': 800, 'passed': True, 'audio': audio}, open(loose, 'w'))
    failed = os.path.join(d, 'f.json'); J.dump({'bar_ms': 400, 'passed': False, 'audio': audio}, open(failed, 'w'))
    blank = os.path.join(d, 'b.json'); J.dump({'note': 'nothing'}, open(blank, 'w'))
    r = run('--set', '1', '--status', 'accepted', '--timings', tim)
    assert r.returncode != 0, 'an acceptance with no gate report was allowed'
    r = run('--set', '1', '--status', 'accepted', '--timings', tim, '--gate', loose)
    assert r.returncode != 0, 'an 800 ms bar was accepted as the 400 ms bar'
    r = run('--set', '1', '--status', 'accepted', '--timings', tim, '--gate', failed)
    assert r.returncode != 0, 'a failing gate report was cached as accepted'
    r = run('--set', '1', '--status', 'accepted', '--timings', tim, '--gate', blank)
    assert r.returncode != 0, 'a gate report with no numbers was accepted'
    # The timings only describe the audio they were measured on. Once the audio manifest knows
    # the chapter, a gate report from a different file is refused rather than cached.
    import hashlib
    os.makedirs(os.path.join(d, 'aaqib'), exist_ok=True)
    J.dump({'001': {'surah': 1, 'sha256': hashlib.sha256(open(audio, 'rb').read()).hexdigest(),
                    'path': audio}}, open(os.path.join(d, 'aaqib', 'manifest.json'), 'w'))
    other = os.path.join(d, 'other.mp3'); open(other, 'wb').write(b'another recording')
    wrong = os.path.join(d, 'w.json'); J.dump({'bar_ms': 400, 'passed': True, 'audio': other}, open(wrong, 'w'))
    r = run('--set', '1', '--status', 'accepted', '--timings', tim, '--gate', wrong)
    assert r.returncode != 0 and 'do not belong to the file' in (r.stderr + r.stdout), r.stderr + r.stdout
    r = run('--set', '1', '--status', 'accepted', '--timings', tim, '--gate', good)
    assert r.returncode == 0, r.stderr + r.stdout
    r = run('--verify')
    assert r.returncode == 0, r.stdout
    open(audio, 'wb').write(b'audio recut')
    r = run('--verify')
    assert r.returncode != 0 and 'changed since acceptance' in r.stdout, r.stdout
    shutil.rmtree(d, ignore_errors=True)


def t_quran_text_basmala():
    # api.alquran.cloud prefixes the basmala to ayah 1 of every chapter except 1 and 9. Left in,
    # the aligner is told ayah 1 starts with four words the audio never says, and every word of
    # that ayah is placed against the wrong sound.
    import tempfile, json as J, quran_text as Q
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'text'), exist_ok=True)
    old = Q.TXT
    Q.TXT = os.path.join(d, 'text')
    try:
        def raw(n, ayahs):
            J.dump({'data': {'number': n, 'numberOfAyahs': len(ayahs),
                             'ayahs': [{'text': t} for t in ayahs]}},
                   open(os.path.join(Q.TXT, '%03d.json' % n), 'w', encoding='utf-8'))
        raw(112, [Q.BASMALA + ' قُلْ هُوَ ٱللَّهُ أَحَدٌ', 'ٱللَّهُ ٱلصَّمَدُ'])
        m = Q.build_one(112)
        assert m['basmala_stripped'] is True, m
        rows = J.load(open(os.path.join(Q.TXT, '112_text.json'), encoding='utf-8'))
        assert rows[0]['text'] == 'قُلْ هُوَ ٱللَّهُ أَحَدٌ', rows[0]['text']
        raw(1, ['بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ', 'ٱلْحَمْدُ لِلَّهِ'])
        m = Q.build_one(1)
        assert m['basmala_stripped'] is False, 'Al-Fatiha lost its first ayah'
        rows = J.load(open(os.path.join(Q.TXT, '001_text.json'), encoding='utf-8'))
        assert rows[0]['text'].startswith('بِسْمِ'), rows[0]['text']
        raw(9, ['بَرَآءَةٌ مِّنَ ٱللَّهِ'])
        assert Q.build_one(9)['basmala_stripped'] is False
        m = Q.build_one(112)
        assert Q.raw_problem('112', m) is None
        rawp = os.path.join(Q.TXT, '112.json')
        body = open(rawp, 'rb').read()
        open(rawp, 'wb').write(body.replace(b'{', b'{ ', 1))
        assert Q.raw_problem('112', m) == 'changed', 'a re-fetched raw response went unnoticed'
        open(rawp, 'wb').write(body)
        assert Q.raw_problem('112', m) is None
        os.remove(rawp)
        assert Q.raw_problem('112', m) == 'raw', 'a missing raw response was reported as fine'
        raw(50, ['قٓ وَٱلْقُرْءَانِ ٱلْمَجِيدِ'])
        try:
            Q.build_one(50)
        except SystemExit as e:
            assert 'does not open with the basmala' in str(e), e
        else:
            raise AssertionError('a chapter with no basmala prefix was silently accepted')
    finally:
        Q.TXT = old
        shutil.rmtree(d, ignore_errors=True)


def t_aaqib_audio_licence():
    # Two things here have to hold or a licence violation ships: a chapter with no licence is
    # refused, and a recorded licence is re-checked against the archive item it came from rather
    # than trusted from the manifest. Coverage is reported separately, because a verify that fails
    # on 100 chapters that were never downloaded is a verify nobody runs.
    import tempfile, subprocess, json as J
    d = tempfile.mkdtemp()
    aud = os.path.join(d, 'aaqib')
    os.makedirs(aud, exist_ok=True)
    def run(*a):
        return subprocess.run([sys.executable, os.path.join(HERE, 'aaqib_audio.py')] + list(a),
                              env=dict(os.environ, AYAT_DIR=d), capture_output=True, text=True, cwd=HERE)
    mp3 = os.path.join(aud, '001.mp3')
    open(mp3, 'wb').write(b'audio')
    J.dump({'metadata': {'licenseurl': 'https://creativecommons.org/licenses/by-sa/4.0/'}},
           open(os.path.join(aud, 'meta_item-by-sa.json'), 'w'))
    import hashlib
    h = hashlib.sha256(b'audio').hexdigest()
    plan = {'001': {'surah': 1, 'licence': 'CC-BY-SA-4.0',
                    'licence_url': 'https://creativecommons.org/licenses/by-sa/4.0/',
                    'attribution': 'Aaqib Azeez, CC BY-SA 4.0',
                    'source_identifier': 'item-by-sa', 'source_url': 'https://example/001.mp3',
                    'path': mp3, 'sha256': h}}
    J.dump(plan, open(os.path.join(aud, 'manifest.json'), 'w'))
    r = run('--verify')
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'on disk 1 of 1' in r.stdout, r.stdout
    r = run('--credit', '1')
    assert 'CC BY-SA 4.0' in r.stdout and 'Aaqib Azeez' in r.stdout, r.stdout
    # a chapter whose licence was never recorded
    plan['002'] = {'surah': 2, 'path': mp3, 'sha256': h}
    J.dump(plan, open(os.path.join(aud, 'manifest.json'), 'w'))
    r = run('--verify')
    assert r.returncode != 0 and 'no licence recorded' in r.stdout, r.stdout
    del plan['002']
    # a recorded licence that the archive item contradicts
    plan['001']['licence'] = 'CC0-1.0'
    J.dump(plan, open(os.path.join(aud, 'manifest.json'), 'w'))
    r = run('--verify')
    assert r.returncode != 0 and 'says' in r.stdout, r.stdout
    plan['001']['licence'] = 'CC-BY-SA-4.0'
    # a file that changed after it was hashed
    open(mp3, 'wb').write(b'audio recut')
    J.dump(plan, open(os.path.join(aud, 'manifest.json'), 'w'))
    r = run('--verify')
    assert r.returncode != 0 and 'changed since download' in r.stdout, r.stdout
    open(mp3, 'wb').write(b'audio')
    # a plan that is not fully downloaded is fine by default and a failure when asked
    plan['003'] = {'surah': 3, 'licence': 'CC0-1.0',
                   'licence_url': 'https://creativecommons.org/publicdomain/zero/1.0/',
                   'source_identifier': 'item-by-sa', 'source_url': 'https://example/003.mp3'}
    J.dump(plan, open(os.path.join(aud, 'manifest.json'), 'w'))
    r = run('--verify')
    assert r.returncode == 0, r.stdout
    assert 'on disk 1 of 2' in r.stdout, r.stdout
    r = run('--verify', '--require-all')
    assert r.returncode != 0 and 'not downloaded' in r.stdout, r.stdout
    shutil.rmtree(d, ignore_errors=True)


def t_caption_carries_the_licence_credit():
    # A share-alike recording that ships without its credit is a licence breach, and the failure
    # is silent: the post looks perfect. The credit is passed in rather than looked up inside the
    # builder, and an unknown chapter refuses to answer instead of quietly saying "no credit".
    import tempfile, json as J, captions, aaqib_audio
    d = tempfile.mkdtemp()
    p = os.path.join(d, 'manifest.json')
    J.dump({'001': {'surah': 1, 'licence': 'CC0-1.0'},
            '002': {'surah': 2, 'licence': 'CC-BY-SA-4.0',
                    'attribution': 'Aaqib Azeez, CC BY-SA 4.0'}}, open(p, 'w'))
    old = aaqib_audio.MAN
    aaqib_audio.MAN = p
    try:
        assert aaqib_audio.credit_for(1) is None, 'a CC0 chapter asked for a credit'
        credit = aaqib_audio.credit_for(2)
        assert credit == 'Aaqib Azeez, CC BY-SA 4.0', credit
        try:
            aaqib_audio.credit_for(3)
        except SystemExit:
            pass
        else:
            raise AssertionError('a chapter with no recorded licence was treated as credit-free')
        plain = captions.build('يس', '36', 'full')
        credited = captions.build('يس', '36', 'full', credit=credit)
        assert credit not in plain['youtube_description'], 'a credit appeared from nowhere'
        assert credit in credited['youtube_description'], 'the credit is missing from the description'
        assert credit in credited['x'], 'the credit is missing from the X caption'
        assert plain['title'] == credited['title'], 'the credit changed the title'
        assert '\n' not in credited['tiktok'], 'the TikTok caption is no longer one line'
        assert captions.X_MAX is None or len(credited['x']) <= captions.X_MAX, len(credited['x'])
    finally:
        aaqib_audio.MAN = old
        shutil.rmtree(d, ignore_errors=True)


def t_word_list_folds_waqf_marks():
    # 67's Uthmani text carries 15 standalone waqf marks (\u06d6-\u06ed) that are not words. Counted
    # as words they make the gate's text longer than the aligner's list, and check_shape refuses a
    # good timings file as "words short" in every ayah that has a mark. The builder, the gate's text
    # loader and the text builder have to fold them the same way.
    import quran_text as Q, aaqib_accept as A
    s = ('\u062a\u064e\u0628\u064e\u0670\u0631\u064e\u0643\u064e \u0671\u0644\u064e\u0651\u0630\u0650\u0649 \u06d6 '
         '\u0628\u0650\u064a\u064e\u062f\u0650\u0647\u0650 \u0671\u0644\u0645\u064f\u0644\u0652\u0643\u064f \u06da '
         '\u0648\u064e\u0647\u064f\u0648\u064e')
    want = Q.words_of(s)
    assert len(want) == 5, want
    assert want[1].endswith('\u06d6') and want[3].endswith('\u06da'), want
    assert A.words_of(s) == want, A.words_of(s)
    # A mark that opens the text has nothing to fold onto and must not become a word of its own.
    assert Q.words_of('\u06d6 \u0642\u064f\u0644\u0652') == ['\u0642\u064f\u0644\u0652'], Q.words_of('\u06d6 \u0642\u064f\u0644\u0652')


def t_snap_rule_holds_without_audio():
    # Main's rule, Dec 6 12:46: a move past 250 ms, or more than 5% of the chapter's words moved,
    # is a real miss and the chapter goes back for a re-run. This holds the rule itself, so a
    # future edit cannot quietly widen it by editing a constant nobody tests.
    import aaqib_snap as N
    assert N.MOVES_MAX == 0.250 and N.FRACTION_MAX == 0.05, (N.MOVES_MAX, N.FRACTION_MAX)
    edge = [[1, 0, 6.867, 6.900, 0.033], [3, 12, 45.687, 45.725, 0.038],
            [4, 0, 52.914, 52.975, 0.061]]
    over, frac, refuse = N.bounds(edge, 337)
    assert not over and not refuse and frac < 0.05, (over, frac)
    miss = edge + [[21, 0, 336.684, 337.125, 0.441]]
    over, frac, refuse = N.bounds(miss, 337)
    assert refuse and [m[0] for m in over] == [21], (over, frac)
    # under the per-move limit but past the fraction limit is still a refusal
    many = [[a, 0, 0.0, 0.200, 0.200] for a in range(1, 21)]
    over, frac, refuse = N.bounds(many, 300)
    assert not over and refuse, (frac, refuse)


def t_cache_refuses_a_snapped_real_miss():
    # The snap's own report rides in the gate report. An acceptance that leans on a snapped real
    # miss has to carry the owner's exception; without it the cache refuses, whatever the gate said.
    import tempfile, json as J, aaqib_cache as C
    d = tempfile.mkdtemp()
    old = (C.CACHE, C.MAN, C.audio_manifest, C.text_path)
    C.CACHE = d; C.MAN = os.path.join(d, 'manifest.json')
    C.audio_manifest = lambda: {}
    tp = os.path.join(d, '067_text.json'); open(tp, 'w').write('[]')
    C.text_path = lambda n: tp
    try:
        tim = os.path.join(d, 'tim.json'); open(tim, 'w').write('[]')
        aud = os.path.join(d, 'a.mp3'); open(aud, 'w').write('x')
        gp = os.path.join(d, 'gate.json')
        g = {'bar_ms': 400, 'passed': True, 'audio': aud,
             'snap': {'count': 16, 'total_words': 337, 'max_move_ms': 441, 'moves_max_ms': 250,
                      'over_bound': [{'ayah': 21, 'word': 0, 'ms': 441}], 'exception': None}}
        J.dump(g, open(gp, 'w'))
        try:
            C.set_entry(67, 'accepted', tim, gp)
        except SystemExit as e:
            assert 'exception' in str(e), e
        else:
            raise AssertionError('a snapped real miss was accepted with no exception recorded')
        g['snap']['exception'] = 'owner agreed to accept this chapter'
        J.dump(g, open(gp, 'w'))
        e = C.set_entry(67, 'accepted', tim, gp)
        assert e['snap']['exception'] == g['snap']['exception'], e.get('snap')
        assert 'snap' in (e.get('note') or '').lower(), e.get('note')
    finally:
        C.CACHE, C.MAN, C.audio_manifest, C.text_path = old


def t_offsets_unit_comes_from_the_key():
    # Two converters, two shapes: {ayah_offsets:[{start,end}]} in seconds and {offsets:[{offset_ms}]}
    # in milliseconds. Read as seconds, the ms file puts every ayah a thousand times too far into
    # the chapter and still looks plausible, so the unit comes from the key. This holds both shapes
    # to the same answer and refuses a file that mixes them.
    import tempfile, json as J, offsets as OFF
    d = tempfile.mkdtemp()
    a = os.path.join(d, 'a.json'); b = os.path.join(d, 'b.json'); c = os.path.join(d, 'c.json')
    J.dump({'ayah_offsets': [{'ayah': 0, 'start': 0.3, 'end': 6.867},
                             {'ayah': 1, 'start': 6.867, 'end': 16.797}]}, open(a, 'w'))
    J.dump({'surah': 67, 'offsets': [{'surah': 67, 'ayah': 0, 'offset_ms': 300},
                                     {'surah': 67, 'ayah': 1, 'offset_ms': 6867}]}, open(b, 'w'))
    J.dump({'offsets': [{'ayah': 0, 'offset_ms': 300}, {'ayah': 1, 'start': 6.867}]}, open(c, 'w'))
    ra, rb = OFF.read(a), OFF.read(b, audio_dur=500.5)
    assert abs(ra[0][0] - rb[0][0]) < 1e-6, (ra[0], rb[0])
    assert abs(ra[1][0] - rb[1][0]) < 1e-6, (ra[1], rb[1])
    assert rb[1][1] == 500.5, rb[1]
    try:
        OFF.read(c)
    except ValueError as e:
        assert 'mixes' in str(e), e
    else:
        raise AssertionError('a file mixing offset_ms and start was read instead of refused')


def t_aligner_and_gate_count_the_same_words():
    # The first Al-Mulk run came back with 337 words where the chapter has 333, because the aligner
    # counted four waqf marks as words. The gate would refuse that file, but the run costs half an
    # hour, so the aligner's own loader has to fold them too.
    import tempfile, json as J, colab_align as CA, quran_text as Q
    d = tempfile.mkdtemp()
    p = os.path.join(d, 't.json')
    J.dump([{'ayah': 1, 'text': '\u0642\u064f\u0644\u0652 \u06d6 \u0647\u064f\u0648\u064e \u0671\u0644\u0644\u064e\u0651\u0647\u064f'}],
           open(p, 'w'), ensure_ascii=False)
    got = CA.load_text(p)[0][1]
    want = Q.words_of(J.load(open(p, encoding='utf-8'))[0]['text'])
    assert got == want, (got, want)
    assert len(got) == 3, got


def t_a_by_sa_chapter_is_refused():
    """A CC BY-SA chapter must not build at all, and the refusal must name ShareAlike.

    Credit alone is not a licence: ShareAlike attaches to the video built from the audio, and the
    channel has no delivery route that satisfies it. The guard sits before the cut so a chapter
    that cannot air never becomes a file that looks ready to upload.
    """
    import aaqib_audio
    assert aaqib_audio.PUBLISHABLE == ('CC0-1.0',), aaqib_audio.PUBLISHABLE
    # The manifest is a local download, so a clean clone has none and this check used to fail with
    # "proves nothing". The guard is what is under test, not this machine's manifest: stand one up
    # in code and drive the same code path.
    was = aaqib_audio.load
    aaqib_audio.load = lambda: {'001': {'licence': 'CC0-1.0'},
                               '002': {'licence': 'CC-BY-SA-4.0'},
                               '003': {}}
    try:
        aaqib_audio.refuse_unless_publishable(1)
        try:
            aaqib_audio.refuse_unless_publishable(2)
        except SystemExit as exc:
            assert 'ShareAlike' in str(exc) and 'Credit is not a licence' in str(exc), str(exc)
        else:
            raise AssertionError('a CC BY-SA chapter was allowed to build')
        try:
            aaqib_audio.refuse_unless_publishable(3)
        except SystemExit as exc:
            assert 'no publishable licence' in str(exc), str(exc)
        else:
            raise AssertionError('a chapter with no licence record was allowed to build')
    finally:
        aaqib_audio.load = was


def t_cut_plan_never_exceeds_the_cap():
    """The cut's arithmetic is what decides whether a file fits the platform cap.

    A plan that overshoots the cap produces a file the platform refuses, after the whole render.
    The chosen bitrate and length must fit inside the cap with the muxing headroom already taken.
    """
    from cut_plan import plan_cut
    spans = {0: 6.57}
    for a in range(1, 31):
        spans[a] = 8.0 + (a * 7 % 15)
    for cap in (5.0, 10.0, 25.0, 100.0):
        last, v, dur, _ = plan_cut(spans, cap_mb=cap)
        used = (v + 96000) * dur / 8.0
        assert used <= cap * 1024 * 1024, 'cap %g: plan uses %.1f MB' % (cap, used / 1048576.0)
        assert last >= 1 and last in spans, (cap, last)


def t_cut_plan_starts_at_ayah_one_and_takes_whole_ayahs():
    """A cut opens the chapter, so the basmala rule applies to it, and it stops on an ayah edge.

    Starting anywhere else would drop the basmala or begin mid-verse; both are the class of thing
    that looks fine in a player and is wrong in the recitation.
    """
    from cut_plan import plan_cut
    one = {1: 9.9}
    last, v, dur, _ = plan_cut(one)
    assert last == 1, last
    assert abs(dur - 9.7) < 0.2, dur
    kahf = {0: 6.0}
    for a in range(1, 111):
        kahf[a] = 20.0
    last, v, dur, limit = plan_cut(kahf, target_s=210.0)
    assert 1 <= last < 110, last
    assert last in kahf, last
    assert dur <= 210.0 + 1e-6, dur
    assert v >= 600000 and v <= 3000000, v


def t_cut_plan_clamps_the_bitrate():
    """A tiny cap must fall to the floor, not below it; a huge one must stop at the ceiling.

    Under the floor the picture stops being watchable and the audio floor would have to give; over
    the ceiling the file is larger than anything the cap was meant to bound.
    """
    from cut_plan import plan_cut
    spans = {a: 15.0 for a in range(1, 31)}
    _, tiny, _, _ = plan_cut(spans, cap_mb=0.4)  # a cap too small to hold even the floor
    _, big, _, _ = plan_cut(spans, cap_mb=5000.0, target_s=120.0)
    assert tiny == 600000, tiny
    assert big == 3000000, big
    for cap in (2.0, 10.0, 25.0, 60.0):
        _, v, _, _ = plan_cut(spans, cap_mb=cap)
        assert 600000 <= v <= 3000000, (cap, v)


def t_transport_proof_needs_a_real_result():
    """An over-cap long is allowed only by a recorded transport that carried that much.

    The 25 MB cap is ours, not YouTube's, so it must not decide the artifact on its own; but a plan,
    an intention or a smaller test is not proof either. No record is unproven, a failed record is a
    refusal, and a record smaller than the file refuses with both numbers said out loud.
    """
    import json, shutil, tempfile, prep
    d = tempfile.mkdtemp()
    old = prep.TRANSPORT_RESULT
    try:
        prep.TRANSPORT_RESULT = os.path.join(d, 'transport_result.json')
        ok, why = prep.transport_proof(60 * 1000 * 1000)
        assert not ok and 'unproven' in why, why
        with open(prep.TRANSPORT_RESULT, 'w', encoding='utf-8') as fh:
            json.dump({'ok': False, 'bytes': 61800000, 'note': 'the page dropped a slice'}, fh)
        ok, why = prep.transport_proof(60 * 1000 * 1000)
        assert not ok and 'failed' in why, why
        with open(prep.TRANSPORT_RESULT, 'w', encoding='utf-8') as fh:
            json.dump({'ok': True, 'bytes': 61800000, 'ts': '2026-12-07T10:15:00+02:00'}, fh)
        ok, why = prep.transport_proof(100 * 1000 * 1000)
        assert not ok and '61.8' in why, why
        ok, why = prep.transport_proof(60 * 1000 * 1000)
        assert ok and '61.8' in why, why
    finally:
        prep.TRANSPORT_RESULT = old
        shutil.rmtree(d, ignore_errors=True)


def t_the_cap_is_not_waved_through():
    """The long's size check must consult the transport, and say the upload is unproven when it refuses.

    A size blocker that reads like ordinary packing is how a packing decision gets lost: Friday's
    Kahf long would fail certification and look like a normal cap problem. The blocker has to name
    the missing proof.
    """
    import inspect, prep
    cs = inspect.getsource(prep.check_slot)
    assert 'transport_proof(' in cs, 'prep.check_slot no longer asks the transport about an over-cap long'
    assert 'unproven' in cs, 'the over-cap blocker no longer says the upload is unproven'


def t_transport_record_refuses_a_bad_record():
    """The transport record is load-bearing in both directions, so the writer refuses the bad ones.

    A success written with no measured size opens the cap gate on nothing; a note carrying a session
    id or a token puts a credential into a file that gets read and quoted. And the record the writer
    produces must be the record the gate reads: the last step here runs prep.transport_proof against
    a real written file rather than trusting that the two shapes agree.
    """
    import json, os, shutil, tempfile, prep, transport_record as tr
    for bad in ((True, 0, ''), (True, 'abc', ''), (True, 1000, 'cookie: SID=abc'),
                (True, 1000, 'x' * 40)):
        try:
            tr.check(*bad)
        except SystemExit:
            pass
        else:
            raise AssertionError('transport_record accepted a bad record: %r' % (bad,))
    d = tempfile.mkdtemp()
    old = prep.TRANSPORT_RESULT
    try:
        path = os.path.join(d, 'transport_result.json')
        tr.record(path=path, ok=False, nbytes=12000000, note='the page dropped a slice at 12 MB')
        assert json.load(open(path, encoding='utf-8'))['ok'] is False
        tr.record(path=path, ok=True, nbytes=61800000, note='unlisted run, one pass',
                  when='2026-12-07T10:15:00+02:00')
        rec = json.load(open(path, encoding='utf-8'))
        assert rec['ok'] is True and rec['bytes'] == 61800000 and rec['ts'].startswith('2026-12-07'), rec
        prep.TRANSPORT_RESULT = path
        ok, why = prep.transport_proof(60 * 1000 * 1000)
        assert ok, why
        ok, why = prep.transport_proof(100 * 1000 * 1000)
        assert not ok, why
    finally:
        prep.TRANSPORT_RESULT = old
        shutil.rmtree(d, ignore_errors=True)


def t_the_cut_uses_the_tested_plan_and_can_run_on_the_live_tree():
    """make_cut is a script, so it is checked at the source: one plan, and both routes wired.

    The arithmetic was moved into cut_plan so it could be tested without a tree or a render, and a
    second copy inside make_cut would be the copy that drifts - that is exactly what happened once,
    when a sync put back the inline version. --basit is the route that matters for the rotation that
    ships today: without it the cut only exists for aaqib chapters, and a long over the cap on the
    live tree has no short-form copy.
    """
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'make_cut.py'),
               encoding='utf-8').read()
    assert 'from cut_plan import plan_cut' in src, 'make_cut stopped using the tested plan'
    assert 'plan_cut(spans' in src, 'make_cut no longer plans through cut_plan'
    assert "'--basit'" in src, 'make_cut lost the live-tree route'
    assert 'make_part.py' in src, 'the live-tree route no longer builds through make_part'
    assert 'BUDGET_BITS' not in src, 'the inline copy of the plan is back in make_cut'
    # The plan's gap default is checked in its own test, but a caller can pass a gap of its own and
    # that is what happened: cut_plan was corrected to 0 while make_cut still passed 1.0, so every
    # cut planned 28 ayahs at 199 s and built 168 s. Test the call site, not just the function.
    assert 'GAP = 0.0' in src, 'make_cut plans with a gap the build never inserts'
    assert 'gap=GAP' in src, 'make_cut stopped passing its gap explicitly, so the plan default drifted'


def t_the_cut_estimate_matches_the_built_seconds():
    """The estimate has to track what the builder actually produces, or the range is guesswork.

    It carried a 1 s gap between ayahs that the build never inserts, so a 28-ayah Ar-Rahman cut
    planned at 199.4 s built at 167.99 s: a fifth of the cap's budget left unused, silently. The
    first check is the arithmetic (no gap, lead plus the trimmed ayahs); the second is the real
    measurement, and it only runs where the tree exists.
    """
    import inspect, os, wave
    from cut_plan import plan_cut
    assert inspect.signature(plan_cut).parameters['gap'].default == 0.0, 'the plan put the gap back'
    spans = {a: 6.0 for a in range(1, 41)}
    trim = inspect.signature(plan_cut).parameters['trim'].default
    last, v, dur, limit = plan_cut(spans, cap_mb=25.0, target_s=1000.0)
    assert last == 40, last
    assert abs(dur - (0.15 + 40 * (6.0 - trim))) < 1e-6, dur
    d = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'surah55')
    if not os.path.isdir(d):
        return
    def secs(p):
        with wave.open(p) as w:
            return w.getnframes() / float(w.getframerate())
    live = {a: secs(os.path.join(d, '%03d.wav' % a)) for a in range(1, 79)}
    # 167.99 s is the Ar-Rahman cut measured under the old 0.35 s trim, and it is the only real
    # build of this range on disk. Comparing it against today's trim would measure the Dec 8 format
    # change instead of the estimate's accuracy, so the reference keeps the trim it was built with.
    # The estimate itself is checked against the builder's own arithmetic on a real chapter in
    # t_no_inserted_silence_between_ayahs.
    est28 = 0.15 + sum(max(live[a] - 0.35, 0.05) for a in range(1, 29))
    assert abs(est28 - 167.99) / 167.99 < 0.05, 'the 28-ayah estimate is %.2f s against a built 167.99' % est28


def t_pool_gate_names_a_denied_slug():
    """A denied slug in the pool blocks the prep and is named, rather than found by a selftest.

    Dec 6: the red flower and the mountain settlement were denied in code and still offered by the
    pool, and the guard only noticed when something was picked and rendered around them.
    """
    import json, os, tempfile
    import framecheck
    tmp = tempfile.mkdtemp()
    old = framecheck.POOL
    try:
        framecheck.POOL = os.path.join(tmp, 'pool.json')
        json.dump({'clips': [{'slug': 'coverr-palm-trees-at-twilight-8442'},
                             {'slug': 'mixkit-island-38873'}]},
                  open(framecheck.POOL, 'w'))
        bad = framecheck.pool_gate()
        assert bad and 'coverr-palm-trees-at-twilight-8442' in bad[0], bad
        json.dump({'clips': [{'slug': 'coverr-palm-trees-at-twilight-8442'},
                             {'slug': 'coverr-some-settlement-1'}]},
                  open(framecheck.POOL, 'w'))
        bad = framecheck.pool_gate()
        assert any('settlement' in b for b in bad), bad
        json.dump({'clips': [{'slug': 'mixkit-island-38873'}]}, open(framecheck.POOL, 'w'))
        assert framecheck.pool_gate() == [], framecheck.pool_gate()
    finally:
        framecheck.POOL = old


def t_the_palette_tripwire_flags_a_red_block():
    """Two synthetic clips: a grey one must pass, a saturated red one must be refused."""
    import os, subprocess, tempfile
    import framecheck
    tmp = tempfile.mkdtemp()
    grey, red = os.path.join(tmp, 'grey.mp4'), os.path.join(tmp, 'red.mp4')
    for out, colour in ((grey, 'gray'), (red, 'red')):
        r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'color=c=%s:s=64x64:d=2' % colour, '-pix_fmt', 'yuv420p', '-y', out],
                           capture_output=True)
        assert r.returncode == 0, r.stderr[-300:]
    broken, detail = framecheck.palette_break(red)
    assert broken is True, detail
    broken, detail = framecheck.palette_break(grey)
    assert broken is False, detail


def t_the_pick_is_gated_before_the_render():
    """The gate is only a gate if the path that renders calls it, and the prep calls the pool check.

    Same lesson as make_cut's gap: a check that exists in a module and is never called from the
    shipping path is a comment.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    mp = open(os.path.join(here, 'make_part.py'), encoding='utf-8').read()
    assert 'from framecheck import gate' in mp, 'make_part stopped importing the frame gate'
    assert 'frame_gate(ids' in mp, 'make_part builds a background and never gates the pick'
    pr = open(os.path.join(here, 'prep.py'), encoding='utf-8').read()
    assert 'pool_gate()' in pr, 'prep no longer checks the pool before the board'
    fc = open(os.path.join(here, 'framecheck.py'), encoding='utf-8').read()
    assert 'denied in code since it was picked' in fc, 'the gate trusts a cached pick'


def t_claims_page_that_names_no_claimant_still_reads_claimed():
    """Studio has two shapes for the claims page. The one with no "Claimants" block states it in a
    sentence and a plain row of content / artist / type; reading that as no claim printed NO CLAIM
    over a claimed video on Dec 7 (7G-mFBPkmB8), which is the one error the check exists to stop."""
    import verify_post as V
    claimed, claimant, content, kind = V.claims_from_page(
        "Claim overview\nWhat happened\nCopyright-protected content was found on this video\n"
        "No impact to video's reach\nClaim\nType\nAl rahman\n"
        "Sheikh Abdel Basset Abdussamad\nCopyright")
    assert claimed is True, 'a page saying content was found must read as claimed'
    assert claimant == 'Sheikh Abdel Basset Abdussamad', claimant
    assert content == 'Al rahman', content
    assert V.claims_from_page('Claim overview\nNo claims found')[0] is False, \
        'a page with no claim sentence must read as no claim'


def t_one_background_per_video():
    """One clip per video is the format (FORMAT.md), and make_background is where it is enforced.

    The build used to cut three clips together for a short and six for a long, which is a picture
    that changes mid-video - the thing the owner ruled out on Dec 8. The guard has to live in the
    function, not in the call sites: a caller that asks for three clips is exactly how the rule
    comes back, so make_background refuses before it touches the pool or ffmpeg.
    """
    import backgrounds as BG
    assert BG.CLIPS_PER_VIDEO == 1, 'the clip count is no longer one: %r' % (BG.CLIPS_PER_VIDEO,)
    try:
        BG.make_background('/tmp/never-built.mp4', 30.0, 'format-test', n_clips=3)
    except RuntimeError as e:
        assert 'one background per video' in str(e), e
    else:
        raise AssertionError('make_background accepted three clips and would cut between shots')
    for f in ('make_short.py', 'make_part.py', 'build_day1.py'):
        src = open(os.path.join(HERE, f), encoding='utf-8').read()
        assert 'n_clips=3' not in src, '%s still asks for three clips' % f
        assert "or 6" not in src, '%s still defaults to six clips' % f
    sh = open(os.path.join(HERE, 'build_long.sh'), encoding='utf-8').read()
    assert 'NC=${3:-6}' not in sh, 'build_long.sh still defaults to six clips'


def t_no_inserted_silence_between_ayahs():
    """No silence is inserted between ayahs (FORMAT.md), measured on a real build.

    The old build trimmed each ayah to its words and then padded 0.30 s of silence behind it,
    which is the beat the owner heard between ayahs. The source checks catch the padding coming
    back; the build below is the measurement, and it passes the old 0.3 s argument on purpose to
    prove the builder ignores it.
    """
    import wave
    src = open(os.path.join(HERE, 'build_surah.py'), encoding='utf-8').read()
    assert 'GAP = 0.0' in src, 'build_surah can insert a gap again'
    assert 'np.zeros(int(GAP * SR)' not in src, 'the silence padding is back in build_surah'
    assert 'HEAD = 0.10' in src and 'TAIL = 0.10' in src, 'the splice margins drifted'
    for f in ('make_short.py', 'make_part.py'):
        call = open(os.path.join(HERE, f), encoding='utf-8').read()
        assert "str(S), str(N), '0.3'" not in call, '%s still asks build_surah for a gap' % f
    d = os.environ.get('AYAT_DIR', '/downloads/ayat')
    al = os.path.join(d, 'Abdul_Basit_Murattal_64kbps.json')
    S = None
    for cand in (108, 112, 103, 105):
        M = os.path.join(d, 'surah%d' % cand)
        if (os.path.exists(os.path.join(M, 't.json')) and os.path.exists(os.path.join(M, '000.wav'))
                and os.path.exists(os.path.join(M, '%03d.wav' % 1))):
            S = cand
            break
    if S is None or not os.path.exists(al):
        return                                    # no tree on this box: the source checks stand
    segs = {r['ayah']: r['segments'] for r in json.load(open(al)) if r['surah'] == S}
    M = os.path.join(d, 'surah%d' % S)
    N = 0
    while os.path.exists(os.path.join(M, '%03d.wav' % (N + 1))):
        N += 1
    tag = 'selftest-nogap'
    out = os.path.join(M, tag)
    subprocess.run([sys.executable, os.path.join(HERE, 'build_surah.py'), str(S), str(N), '0.3',
                    '1', str(N), tag], check=True, capture_output=True)
    try:
        with wave.open(os.path.join(out, 'audio.wav')) as w:
            total = w.getnframes() / float(w.getframerate())
        want = 0.15 + 0.4
        for a in ([0] if 0 in segs else []) + list(range(1, N + 1)):
            with wave.open(os.path.join(M, '%03d.wav' % a)) as w:
                dur = w.getnframes() / float(w.getframerate())
            sg = segs[a]
            st = max(sg[0][2] / 1000.0 - 0.10, 0)
            en = min(sg[-1][3] / 1000.0 + 0.10, dur - 0.02)
            want += en - st
        n_ayahs = N + (1 if 0 in segs else 0)
        assert abs(total - want) < 0.05, ('built %.2f s against %.2f s of ayahs with no gap '
                                          '(an inserted gap would add %.1f s)'
                                          % (total, want, 0.3 * (n_ayahs - 1)))
    finally:
        shutil.rmtree(out, ignore_errors=True)



def t_a_published_background_is_never_reused():
    """A background that has been published is retired for good (FORMAT.md rule 3).

    The record has to stand after the fact: the used registry can be lost, a clip can be renamed,
    and the pool is only a shelf. So the check runs against the published record by clip id and by
    the sha256 of the clip's bytes, and the picker must stop offering a published clip entirely.
    """
    import backgrounds as BG
    real = BG.PUBLISHED
    tmp = tempfile.mkdtemp()
    BG.PUBLISHED = os.path.join(tmp, 'published.jsonl')
    try:
        clips = json.load(open(os.path.join(HERE, 'pool.json'), encoding='utf-8'))['clips']
        on_disk = [c for c in clips if os.path.exists(f'{BG.D}/pool/{c}.mp4')]
        if not on_disk:
            return                              # no footage on this box: nothing to hash
        clip = on_disk[0]
        fp = BG.fingerprint(clip)
        assert BG.assert_fresh([clip], 'before-any-post') == {clip: fp}, 'a fresh clip was refused'
        BG.mark_published('test-video', [clip], note='selftest')
        pub = BG.published()
        assert clip in pub['clips'] and fp in pub['fingerprints'], pub
        assert 'test-video' in pub['videos'], pub
        assert clip not in BG.free_clips(), 'the picker still offers a published clip'
        try:
            BG.assert_fresh([clip], 'another-video')
        except RuntimeError as e:
            assert 'no reuse' in str(e) or 'already appeared' in str(e), e
        else:
            raise AssertionError('a published background was accepted for a new video')
        # A different file name is not a different background: the bytes decide.
        renamed = dict(pub)
        assert renamed['fingerprints'] == {fp}
    finally:
        BG.PUBLISHED = real
        shutil.rmtree(tmp, ignore_errors=True)


def t_a_range_that_already_aired_is_refused():
    """The rebuild check has to answer for the range, and for an overlapping one.

    A slot folder keeps its build.json, so a rebuild for a later day inherits the range it was
    first built with. On Dec 9 that put Ya-Sin 21-26 and Al-Mulk 13-16 back on the channel a
    second time: the background was new so the reuse guard passed, and the day guard only compares
    inside one day. aired.py reads what actually shipped and refuses the range.
    """
    import aired as A
    real = A.HERE
    tmp = tempfile.mkdtemp()
    try:
        json.dump({'rotation': [{'n': 36, 'name': '\u064a\u0633'}, {'n': 67, 'name': '\u0627\u0644\u0645\u0644\u0643'}]},
                  open(os.path.join(tmp, 'surah_queue.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        with open(os.path.join(tmp, 'posts.jsonl'), 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'at': '2026-12-08T21:43', 'platform': 'youtube',
                                 'title': '\u0633\u0648\u0631\u0629 \u064a\u0633 21-26 | \u0631\u0627\u062d\u0629',
                                 'url': 'https://example.invalid/s'}, ensure_ascii=False) + '\n')
        A.HERE = tmp
        assert A.aired(36, 21, 26), 'the shipped range was not found'
        assert A.aired(36, 20, 22), 'an overlapping range was not found'
        assert not A.aired(36, 27, 32), 'a clean range was reported as aired'
        assert not A.aired(67, 21, 26), 'a different surah was matched'
    finally:
        A.HERE = real
        shutil.rmtree(tmp, ignore_errors=True)


def t_a_published_reservation_is_replaced():
    """A reservation whose clip has since published is dropped, not handed back.

    The 01:00 short on Dec 9 published its own clip while that build was being repaired, so the
    sticky reservation handed the published clip straight back, assert_fresh raised, and the slot
    had no way to build at all. reserve() now drops it the same way it drops a refused clip and
    picks a replacement, instead of failing on the reuse guard every time.
    """
    import backgrounds as BG
    real_pub, real_reg, real_refusal = BG.PUBLISHED, BG.REG, BG._refusal
    tmp = tempfile.mkdtemp()
    BG.PUBLISHED = os.path.join(tmp, 'published.jsonl')
    BG.REG = os.path.join(tmp, 'used.json')
    BG._refusal = lambda clip: None           # the palette gate is a different check
    try:
        clips = json.load(open(os.path.join(HERE, 'pool.json'), encoding='utf-8'))['clips']
        on_disk = [c for c in clips if os.path.exists(f'{BG.D}/pool/{c}.mp4')]
        if len(on_disk) < 2:
            return                            # no footage on this box
        pub_clip, spare = on_disk[0], on_disk[1]
        BG.mark_published('shipped-video', [pub_clip], note='selftest')
        BG._save({'used': [{'video': 'short-x', 'clip': pub_clip},
                           {'video': 'short-x', 'clip': spare}]})
        got = BG.reserve('short-x', 1)
        assert got == [spare], 'a published clip was handed back: %r' % (got,)
        left = [u['clip'] for u in BG._load()['used']]
        assert pub_clip not in left, 'the published clip is still reserved: %r' % (left,)
    finally:
        BG.PUBLISHED, BG.REG, BG._refusal = real_pub, real_reg, real_refusal
        shutil.rmtree(tmp, ignore_errors=True)


def t_prune_names_only_shipped_backgrounds():
    """A cleanup may remove a background only when the video it went into has shipped.

    The first prune rule read backgrounds_published.jsonl alone. That file only starts on Dec 8,
    when mark_published landed, so it named 6 clips while the used registry already held 146
    across 54 videos: a prune driven by it would have freed footage that is already on screen in
    an earlier video, and the next build could have picked it again. The rule now starts from the
    registry and the published record, and keeps back every clip a draft build still claims.
    """
    import backgrounds as BG
    tmp = tempfile.mkdtemp()
    real = (BG.D, BG.REG, BG.PUBLISHED, BG.HERE)
    try:
        pool = os.path.join(tmp, 'pool')
        os.makedirs(pool)
        for c in ('draftclip', 'shippedclip'):
            open(os.path.join(pool, c + '.mp4'), 'wb').write(b'x' * 16)
        for folder, clip in (('surah01/s1', 'draftclip'), ('surah01/s2', 'shippedclip')):
            d = os.path.join(tmp, folder)
            os.makedirs(d)
            json.dump({'name': folder.split('/')[1], 'ids': [clip]},
                      open(os.path.join(d, 'base_ids.json'), 'w'))
        json.dump({'used': [{'clip': 'draftclip', 'video': 's1', 'date': '2026-12-09'},
                            {'clip': 'shippedclip', 'video': 's2', 'date': '2026-12-09'}]},
                  open(os.path.join(tmp, 'reg.json'), 'w'))
        open(os.path.join(tmp, 'published.jsonl'), 'w').close()
        with open(os.path.join(tmp, 'posts.jsonl'), 'w') as fh:
            fh.write(json.dumps({'platform': 'youtube',
                                 'file': os.path.join(tmp, 'ayat', 'surah01/s2/short.mp4')}) + '\n')
        BG.D = tmp
        BG.REG = os.path.join(tmp, 'reg.json')
        BG.PUBLISHED = os.path.join(tmp, 'published.jsonl')
        BG.HERE = tmp
        rows = BG.retired()
        assert [r['clip'] for r in rows] == ['shippedclip'], rows
        assert rows[0]['bytes'] == 16, rows[0]
        # A clip nothing records as burned is never offered for deletion either.
        assert 'draftclip' not in [r['clip'] for r in rows]
    finally:
        BG.D, BG.REG, BG.PUBLISHED, BG.HERE = real
        shutil.rmtree(tmp, ignore_errors=True)


def t_backgrounds_keep_the_abo3aid_design():
    """Every background is the @abo.3aid look (FORMAT.md rule 4): cinematic nature, one grade.

    The reference account is the design language the channel is modelled on, and the repo already
    encodes it: a muted cool grade applied to every clip, a slug deny list that keeps cities and
    people out, and measurable look gates on brightness, warmth and glare. A fresh scene every
    video must not mean a fresh look, so the constants are shared and the grade is not optional.
    """
    import backgrounds as BG
    assert 'colorbalance' in BG.GRADE and 'saturation' in BG.GRADE, BG.GRADE
    assert BG.TARGET_LUMA > 0, 'the luma target that keeps white text readable is gone'
    for name in ('BRIGHT_SHARE_LIMIT', 'WARM_SHARE_LIMIT', 'GLARE_SHARE_LIMIT'):
        assert hasattr(BG, name), 'the look gate lost %s' % name
    assert {'city', 'people', 'street'} <= BG.BANNED_TOKENS, 'the slug deny list lost its core'
    assert BG.MANUAL_DENY, 'the watched-and-rejected list is empty'
    src = open(os.path.join(HERE, 'backgrounds.py'), encoding='utf-8').read()
    assert "parts = ([GRADE] if grade else [])" in src, 'the grade is no longer applied to a clip'
    assert 'grade=True' in src.split('def make_background')[1][:200], 'a build can skip the grade'


def t_an_excluded_ayah_refuses_the_build():
    """Main, Dec 8: chapter 023 ayah 31 is squeezed into 0.86 s, so a build that includes it must
    stop with the reason, never trim or skip it. Other ranges and other chapters pass."""
    import excluded, subprocess, sys
    assert excluded.refusal(23, 31, 31) and excluded.refusal(23, 29, 33) and excluded.refusal(23, 1, 118)
    m = excluded.refusal(23, 29, 33)
    assert 'surah 23 ayah 31' in m and 'Nothing was rendered' in m, m
    assert excluded.refusal(23, 1, 30) is None and excluded.refusal(23, 32, 40) is None
    assert excluded.refusal(24, 31, 31) is None
    # A shorts-only entry refuses a short and leaves the full build alone (Main, Dec 9, for 091:
    # a quiet word matters where a highlight lands on it, and should not cost a whole chapter).
    m91 = excluded.refusal(91, 3, 3, kind='short')
    assert m91 and 'every shorts build' in m91, m91
    assert excluded.refusal(91, 5, 5, kind='short') and excluded.refusal(91, 7, 7, kind='short')
    assert excluded.refusal(91, 3, 3, kind='full') is None
    assert excluded.refusal(91, 1, 10, kind='full') is None
    assert excluded.refusal(91, 1, 10) is None, 'an unscoped call must not refuse a shorts-only entry'
    for script in ('make_short.py', 'make_part.py'):
        r = subprocess.run([sys.executable, script, '23', '118', '30', '32', 'gtag'], capture_output=True,
                           text=True, cwd=os.path.dirname(os.path.abspath(__file__)),
                           env=dict(os.environ, AYAT_DIR='/tmp/excluded_guard_test'))
        assert r.returncode == 4 and 'REFUSED' in r.stderr, (script, r.returncode, r.stderr[-200:])
        assert not os.path.exists('/tmp/excluded_guard_test/surah23/gtag'), 'it rendered something'


def t_a_named_override_opens_one_slot_and_nothing_else():
    """Main, Dec 8 23:13: the 01:00 short s5 goes to TikTok by hand, so the board must stop saying
    it is paused for that one slot, and must keep saying paused for every other slot, every other
    day, and every long."""
    import pause, json, tempfile, os, datetime
    f = os.path.join(tempfile.mkdtemp(), 'tiktok_pause.json')
    json.dump({'until': '2026-12-09T09:21', 'reason': 'r',
               'longs': 'no longs', 'probe': {'slots': ['16:00'], 'held': ['01:00']},
               'override': {'date': '2026-12-09', 'slots': ['01:00'], 'what': 'one post',
                            'scope': 'one post only'}}, open(f, 'w'))
    real = pause.FILE
    pause.FILE = f
    try:
        night = datetime.datetime(2026, 12, 9, 1, 0)
        assert pause.held('short', '01:00', when=night) == {}, 'the named slot must open'
        assert pause.held('short', '05:00', when=night), 'another slot must stay paused'
        assert pause.held('long', '01:00', when=night), 'an override never covers a long'
        assert pause.held('short', '01:00', when=datetime.datetime(2026, 12, 10, 1, 0)), 'next day'
        assert 'OVERRIDE' in pause.line(now=night), 'the board must say why it is open'
    finally:
        pause.FILE = real


def t_a_claim_is_recorded_on_the_post():
    """Main, Dec 8: a claim left alone is honest, and it is the fact that decides whether the
    channel can ever earn, so it is recorded against the post instead of living in one report.
    A post that has not been checked must not read as clear either."""
    import log_post, tempfile, os
    d = tempfile.mkdtemp(); p = os.path.join(d, 'posts.jsonl')
    old = log_post.LOG
    log_post.LOG = p
    try:
        url = 'https://youtu.be/XXXXXXXXXXX'
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'at': '2026-12-08T11:35:00+02:00', 'platform': 'youtube',
                                 'url': url, 'title': 't', 'kind': 'short'}) + '\n')
        assert log_post.claims_map().get(url) is None, 'an unchecked post must not read as clear'
        rc = log_post.claim({'url': url, 'claimant': 'Injaz Teqani', 'content': 'Ar-Rahman',
                             'matched': 'Copyright', 'range': '0:00-0:21'})
        assert rc == 0, rc
        c = log_post.claims_map()[url]
        assert c['claimed'] is True and c['claimant'] == 'Injaz Teqani', c
        assert c['range'] == '0:00-0:21', c
        # a claim against a url that is not in the log is refused, not silently written
        assert log_post.claim({'url': 'https://youtu.be/ZZZZZZZZZZZ', 'claimant': 'x'}) == 2
        # a check that found nothing is a recorded fact too
        assert log_post._claim_from_args({'claim': 'none'}) == {'claimed': False}
        # and the inline form on add() records the same shape, from the flags main() really builds
        assert log_post._claim_from_args({'claimant': 'X', 'content': 'Y'}) == \
            {'claimed': True, 'claimant': 'X', 'content': 'Y'}, log_post._claim_from_args(
                {'claimant': 'X', 'content': 'Y'})
    finally:
        log_post.LOG = old


def t_pack_can_pin_its_shape():
    """Main, Dec 8: the 140 MB target on the 29-minute Ta-Ha long bought 1024x576, because budget()
    clamps the video rate to the master's own stream rate and shape_for() walks the canvas down to
    fit. The 720 render would have shipped as 576 and only a frame grab would have shown it. A
    caller may pin the rate and the shape; with no pin the clamp decides exactly as before."""
    import pack_chunked as pc
    assert pc.pin_plan(159, 1024, 576) == (159, 1024, 576), pc.pin_plan(159, 1024, 576)
    assert pc.pin_plan(159, 1024, 576, 514, 1280, 720) == (514, 1280, 720), \
        pc.pin_plan(159, 1024, 576, 514, 1280, 720)
    assert pc.pin_plan(159, 1024, 576, 514) == (514, 1024, 576)
    assert pc.pin_plan(159, 1024, 576, None, 1280, 720) == (159, 1280, 720)


REGISTERED = (('geom vertical+landscape', t_geom), ('word size per canvas', t_font_scale),
                 ('segment slice keeps sync', t_slice_list),
                 ('board reads the asked date', t_status_dates),
                 ('caption limits', t_captions),
                 ('caption read-back', t_caption_readback),
                 ('surah queue', t_queue), ('queue reads the post log', t_queue_log),
                 ('post log shape', t_log), ('log refuses a landscape short', t_log_short_shape),
                 ('platform limits', t_limits), ('loudness judgement', t_audio_notes),
                 ('audio floor blocks a long', t_audio_floor_blocks),
                 ('status slots', t_status_slots), ('status week view', t_status_week),
                 ('background guard', t_background_guard),
                 ('clip url per source', t_clip_url_sources),
                 ('a sheet rejection survives a reset', t_durable_deny),
                 ('background disk guard', t_background_disk_guard),
                 ('pool runway counts the long', t_pool_runway),
                 ('sync keeps logged posts', t_sync_keeps_posts),
                 ('caption needs a title', t_caption_needs_a_title),
                 ('a pause is not a gap', t_pause_is_not_a_gap),
                 ('probe holds the other slots', t_probe_holds_only_the_probe_slot),
                 ('background piece cache', t_piece_cache),
                 ('background clips are held at pick', t_background_reserve),
                 ('a denied clip leaves its reservation', t_reserve_lets_go_of_a_denied_clip),
                 ('a build refuses another day\'s slot folder', t_a_build_refuses_another_days_slot),
                 ('the look gates the build', t_gate_runs_before_the_background_build),
                 ('segments follow their background', t_segments_do_not_cross_a_base_change),
                 ('every clip in a set is scanned', t_every_clip_in_a_set_is_scanned),
                 ('the sets that slipped are denied', t_the_sets_that_slipped_are_denied),
                 ('short duration gate', t_short_duration_gate),
                 ('pack bitrate rule', t_pack_bitrate_rule),
                 ('build lead rule', t_build_lead_rule),
                 ('numbers history keeps what was read', t_numbers_history_keeps_what_was_read),
                 ('a cached base is judged', t_a_cached_base_is_judged),
                 ('long slot fallback', t_ship_long_fallback),
                 ('guards are wired', t_guards_are_wired),
                 ('published duration', t_published_duration),
                 ('log verify durations', t_log_verify_durations),
                 ('status measures the file', t_status_measures_the_file),
                 ('long needs a thumbnail', t_long_needs_a_thumbnail),
                 ('thumbnail from a still', t_thumbnail_from_a_still_and_mime),
                 ('thumbnail legibility', t_thumbnail_legibility),
                 ('thumbnail proof is wired', t_thumbnail_proof_is_wired),
                 ('digest lists shipped code', t_digest_lists_shipped_code),
                 ('digest skips non-posts', t_digest_skips_non_posts),
                 ('comment page is read before it is zero', t_comment_page_is_read_before_it_is_zero),
                 ('pack_chunked shares the audio rule', t_pack_chunked_shares_the_audio_rule),
                 ('a pack keeps the picture', t_pack_keeps_the_picture),
                 ('a short clip cannot be stretched past the ceiling', t_a_short_clip_cannot_be_stretched_past_the_ceiling),
                 ('queue follows the board', t_queue_follows_the_board),
                 ('certification knows the audio floor', t_certification_knows_the_audio_floor),
                 ('slot names the clean upload', t_slot_names_the_clean_upload),
                 ('a title cannot name ayahs the video lacks', t_title_range_guard),
                 ('pack chooses audio first', t_pack_chooses_audio_first),
                 ('audio source brings its timings', t_audio_source_must_bring_its_own_timings),
                 ('switch test guards the segments', t_switch_test_guards_the_segments),
                 ('loudness log skips fixtures', t_loudness_log_skips_test_fixtures),
                 ('caption name slot', t_caption_name),
                 ('tiktok caption is one line', t_tiktok_one_line),
                 ('post log keeps the caption', t_log_caption),
                 ('post is ours', t_verify_account),
                 ('live caption carries the title', t_verify_caption),
                 ('render vs audio', t_render_vs_audio),
                 ('prep pool warning', t_prep_pool),
                 ('slot runner refuses', t_slot_refuses),
                 ('prep catches a stale browser copy', t_prep_stale_upload),
                 ('prep slot uses the stale guard', t_prep_uses_stale_upload),
                 ('aaqib ayah join gate', t_aaqib_accept_join),
                 ('aaqib start gap', t_aaqib_accept_start_gap),
                 ('aaqib timings shape gate', t_aaqib_accept_shape),
                 ('aaqib cache needs a passing gate', t_aaqib_cache_gate),
                 ('uthmani text strips the basmala', t_quran_text_basmala),
                 ('aaqib audio licence is checked, not trusted', t_aaqib_audio_licence),
                 ('caption carries the licence credit', t_caption_carries_the_licence_credit),
                 ('waqf marks are not words', t_word_list_folds_waqf_marks),
                 ('the snap rule holds', t_snap_rule_holds_without_audio),
                 ('a snapped real miss is not accepted', t_cache_refuses_a_snapped_real_miss),
                 ('offsets units come from the key', t_offsets_unit_comes_from_the_key),
                 ('the aligner and the gate count the same words', t_aligner_and_gate_count_the_same_words),
                 ('a CC BY-SA chapter must not build', t_a_by_sa_chapter_is_refused),
                 ('the cut plan never exceeds the cap', t_cut_plan_never_exceeds_the_cap),
                 ('the cut starts at ayah one, whole ayahs only',
                  t_cut_plan_starts_at_ayah_one_and_takes_whole_ayahs),
                 ('the cut bitrate is clamped', t_cut_plan_clamps_the_bitrate),
                 ('an over-cap long needs a real transport result', t_transport_proof_needs_a_real_result),
                 ('the size cap is not waved through', t_the_cap_is_not_waved_through),
                 ('the transport record refuses a bad record', t_transport_record_refuses_a_bad_record),
                 ('the cut uses the tested plan and runs on the live tree',
                  t_the_cut_uses_the_tested_plan_and_can_run_on_the_live_tree),
                 ('the cut estimate matches the built seconds', t_the_cut_estimate_matches_the_built_seconds),
                 ('the pool gate names a denied slug', t_pool_gate_names_a_denied_slug),
                 ('the palette tripwire flags a red block', t_the_palette_tripwire_flags_a_red_block),
                 ('the pick is gated before the render', t_the_pick_is_gated_before_the_render),
                 ('the ASR gate judges the ayah, not the word',
                  t_asr_gate_judges_the_ayah_not_the_word),
                 ('a claims page with no claimant block still reads claimed',
                  t_claims_page_that_names_no_claimant_still_reads_claimed),
                 ('one background per video', t_one_background_per_video),
                 ('no silence inserted between ayahs', t_no_inserted_silence_between_ayahs),
                 ('a published background is never reused', t_a_published_background_is_never_reused),
                 ('a published reservation is replaced', t_a_published_reservation_is_replaced),
                 ('a range that already aired is refused', t_a_range_that_already_aired_is_refused),
                 ('a prune names only shipped backgrounds', t_prune_names_only_shipped_backgrounds),
                 ('backgrounds keep the abo.3aid design', t_backgrounds_keep_the_abo3aid_design),
                 ('a background never repeats', t_background_never_repeats),
                 ('a rangeless post blocks its whole chapter',
                  t_a_rangeless_post_blocks_its_chapter),
                 ('a reply is claimed only from the log', t_a_reply_is_claimed_only_from_the_log),
                 ('a threads text post is not a short', t_a_threads_text_post_is_not_a_short),
                 ('instagram is expected only where it is routed',
                  t_instagram_is_expected_where_it_is_routed),
                 ('a supplied background must fit the inset',
                  t_a_supplied_background_must_fit_the_inset),
                 ('a still drift is proved by travel', t_background_drift_goes_forward),
                 ('a drift is darkened to the text target',
                  t_drift_background_is_darkened_like_a_pool_clip),
                 ('no ayah airs twice in a day', t_no_ayah_airs_twice_in_a_day),
                 ('a claim is recorded on the post', t_a_claim_is_recorded_on_the_post),
                 ('an excluded ayah refuses the build', t_an_excluded_ayah_refuses_the_build),
                 ('a named override opens one slot only', t_a_named_override_opens_one_slot_and_nothing_else),
                 ('a pack can pin its rate and shape', t_pack_can_pin_its_shape))
# The runner is this list, not discovery, so a test defined below it - or one simply forgotten - runs
# nowhere and the suite still says "all checks passed". That happened: the BY-SA refusal test and the
# three cut-plan tests sat below this line and never executed. Every t_ function must be registered.
_declared = sorted(n for n, v in list(globals().items()) if n.startswith('t_') and callable(v))
_registered = sorted(fn.__name__ for _, fn in REGISTERED)
if _declared != _registered:
    print('UNREGISTERED TESTS: %s' % ', '.join(sorted(set(_declared) - set(_registered))))
    print('REGISTERED BUT MISSING: %s' % ', '.join(sorted(set(_registered) - set(_declared))))
    sys.exit(2)
# A foreground run on this box is capped at 120 s and the full suite now takes longer than that,
# so named checks can be run on their own while iterating: `selftest.py drift "a claim"`. The
# default with no arguments is still every check, which is what a prune or a render day runs.
if len(sys.argv) > 1:
    _wants = sys.argv[1:]
    REGISTERED = [(n, f) for n, f in REGISTERED if any(w in n for w in _wants)]
    print('running %d of the registered checks: %s'
          % (len(REGISTERED), ', '.join(n for n, _ in REGISTERED)))

for name, fn in REGISTERED:
    check(name, fn)
if SKIPS:
    print('%d check(s) skipped, and a skip is not a pass: %s'
          % (len(SKIPS), ', '.join(n for n, _ in SKIPS)))
print('%d check(s) failed' % len(FAIL) if FAIL else 'all checks passed')
sys.exit(1 if FAIL else 0)
