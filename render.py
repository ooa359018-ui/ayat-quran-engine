# Shared v2 render chain: word-by-word Amiri over a fresh real-footage background,
# rounded inset on black, Abdul Basit audio.
#
#   from render import render, verify, gate
#   render(parts_dir, out, T, fps=30, crf=22)
#   verify(out, T)      -> raises if the render is shorter than the audio
#   gate(out)           -> runs check_readability, raises if the text is unreadable
#
# make_short.py and make_part.py both call this, so the two chains cannot drift.
import hashlib, json, os, subprocess, sys, time

from geom import CW, CH, MX, MY  # canvas size follows AYAT_ASPECT

HERE = os.path.dirname(os.path.abspath(__file__))


def lead_fade():
    """Seconds of fade from black at the head of a render: none.

    A fade from black makes frame 0 pure black, and any platform that takes its poster from the
    first frame shows a black rectangle where the video is. Measured on a shipped short on Dec 7:
    the frame at t=0 read 0.0 mean brightness while t=0.2 read 33.3, so the poster on X and the
    default cover on Pinterest were both black on a video that is fine a fifth of a second in.
    The hook a short needs is a picture, not a fade. The audio still fades in; only the picture
    starts on the first real frame.
    """
    return 0.0


def filter_chain(T, fps=30, fade_out=1.0, fade_in=None):
    F = max(T - fade_out, 0.5)
    if fade_in is None:
        fade_in = lead_fade()
    return ("[1:v]format=gray[m];[0:v]format=yuv420p[f];[f][m]alphamerge[fm];"
            "color=black:s=%dx%d:r=%d[bg];"
            "[bg][fm]overlay=%d:%d:format=auto,format=yuv420p[a];"
            "[2:v]fps=%d,format=yuv420p[tx];"
            # lighten runs in gbrp, not in yuv420p. The chroma planes of yuv420p are centred on
            # 128, so max(background_U, 128) and max(background_V, 128) drag every low-chroma
            # background to neutral: a green forest rendered monochrome on the Dec 8 rebuild, and a
            # red-rock clip rendered magenta before it. Packed rgb24 does not fix it (ffmpeg
            # negotiates blend back to yuv); gbrp does. The result goes back to yuv420p to encode.
            "[a]format=gbrp[ar];[tx]format=gbrp[tr];"
            "[ar][tr]blend=all_mode=lighten%s,"
            "fade=t=out:st=%.3f:d=1,format=yuv420p[v];"
            "[3:a]afade=t=in:d=0.2,afade=t=out:st=%.3f:d=0.9,"
            "loudnorm=I=-15:TP=-1.5:LRA=11[au]" % (CW, CH, fps, MX, MY, fps,
                                                  (",fade=t=in:st=0:d=%.2f" % fade_in)
                                                  if fade_in else "", F, F))


def build_cmd(parts, out, T, fps=30, crf=22, bitrate=None, audio_bitrate='128k', channels=2):
    v = ['-c:v', 'libx264', '-preset', 'veryfast']
    if bitrate:
        v += ['-b:v', bitrate, '-maxrate', bitrate, '-bufsize', '600k', '-r', str(fps)]
    else:
        v += ['-crf', str(crf)]
    return (['ffmpeg', '-y', '-v', 'error',
             '-stream_loop', '-1', '-i', f'{parts}/base.mp4',
             '-loop', '1', '-i', f'{parts}/mask.png',
             '-f', 'concat', '-safe', '0', '-i', f'{parts}/list.txt',
             '-i', f'{parts}/audio.wav',
             '-filter_complex', filter_chain(T, fps),
             '-map', '[v]', '-map', '[au]'] + v +
            # loudnorm resamples to 192 kHz internally; without an explicit -ar the encoder
            # keeps that, so every file came out 96 kHz AAC for no benefit. 44.1 kHz is what
            # the sources are and what YouTube/TikTok/TikTok re-serve.
            ['-c:a', 'aac', '-b:a', audio_bitrate, '-ar', '44100', '-ac', str(channels),
             '-movflags', '+faststart', '-t', f'{T:.3f}', out])


def _list_entries(parts):
    """The word list as (image, seconds) pairs, in order."""
    entries, cur = [], None
    for line in open(os.path.join(parts, 'list.txt'), encoding='utf-8'):
        s = line.strip()
        if s.startswith('file '):
            cur = s[5:].strip().strip("'")
        elif s.startswith('duration ') and cur:
            entries.append((cur, float(s.split()[1])))
    return entries


def slice_list(parts, t0, t1, dst):
    """Write the concat list for [t0, t1).

    A segment has to start and end on exactly the frames the single-pass render would have, or the
    words drift by a frame at every seam. The list is sliced by time and a partly covered word
    keeps its image for the remainder, so the frame at t0 is the same frame either way.
    """
    t = 0.0
    out = []
    for name, d in _list_entries(parts):
        a, b = t, t + d
        lo, hi = max(a, t0), min(b, t1)
        if hi - lo > 1e-4:
            out.append((name, hi - lo))
        t = b
    with open(dst, 'w', encoding='utf-8') as fh:
        for name, dur in out:
            fh.write("file '%s'\nduration %.6f\n" % (name, dur))
    return out


def normalize_audio(parts, channels=2, sr=44100):
    """Normalise the whole recitation once, so every segment shares one gain.

    A per-segment loudnorm would give each seam its own level, which is audible. The single-pass
    render normalises on the fly; doing it once to a wav gives the same target and a stable level.
    """
    src = os.path.join(parts, 'audio.wav')
    dst = os.path.join(parts, 'norm.wav')
    if not (os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src)):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', src,
                        '-af', 'loudnorm=I=-15:TP=-1.5:LRA=11',
                        '-ar', str(sr), '-ac', str(channels), dst], check=True)
    return dst


def _seg_filter(t_local, fps, fade_in, fade_out_st):
    # A last segment shorter than the fade used to compute a negative start, which ffmpeg
    # rejects outright ('Value -0.440000 for parameter st out of range') and the whole short
    # failed after every other segment had rendered. Clamp the start at zero: a short tail
    # then fades from its own beginning, which is what it should look like.
    fade_out_st = None if fade_out_st is None else max(0.0, fade_out_st)
    chain = ("[1:v]format=gray[m];[0:v]format=yuv420p[f];[f][m]alphamerge[fm];"
             "color=black:s=%dx%d:r=%d[bg];"
             "[bg][fm]overlay=%d:%d:format=auto,format=yuv420p[a];"
             "[2:v]fps=%d,format=yuv420p[tx];"
             # gbrp, not yuv420p: the chroma planes are centred on 128, so a lighten in yuv drags
             # every low-chroma background to neutral (a green forest came out monochrome on the
             # Dec 8 rebuild) and pushes the others to magenta (a red-rock clip came out purple).
             # Packed rgb24 does not help - ffmpeg negotiates blend back to yuv and the colour goes
             # again; gbrp keeps it. Measured on one frame: 0.54 saturation in, 0.03 out in yuv,
             # 0.54 out in gbrp. Same fix in filter_chain, which the long's renderer uses.
             "[a]format=gbrp[ar];[tx]format=gbrp[tr];"
             "[ar][tr]blend=all_mode=lighten" % (CW, CH, fps, MX, MY, fps))
    if fade_in:
        chain += ",fade=t=in:st=0:d=%.2f" % fade_in
    if fade_out_st is not None:
        chain += ",fade=t=out:st=%.3f:d=1" % fade_out_st
    chain += ",format=yuv420p[v];"
    afx = []
    if fade_in:
        afx.append('afade=t=in:d=0.2')
    if fade_out_st is not None:
        afx.append('afade=t=out:st=%.3f:d=0.9' % fade_out_st)
    chain += "[3:a]" + (','.join(afx) + ',' if afx else '') + "anull[au]"
    return chain


def segment_stamp(parts, **encode):
    """One segment name, built from every parameter that changes the segment's bytes.

    Segments are reused when the file exists and its duration matches, which is how a rebuild after
    a background change spliced the previous footage into the front of a new cut: _seg00 and
    _seg01 on disk had been rendered against a base.mp4 that had since been replaced, and nothing in
    their names said so. Then the same trap fired again on the encode: a master re-rendered at a
    different bitrate found the old segments, matched their durations, and joined the old rate back
    in. Four versions of this bug in one evening (the clip reservation, the background, the
    timeline source, the encode rate) are one bug: a cache key that names the thing that was
    easiest to reach instead of everything that shaped the work.

    So this is the only place a segment name is made, and it takes the same keyword dict the
    encoder is driven by. Add a knob to the encode, put it in that dict, and the name follows.
    Nothing here is chosen by hand, so nothing can be forgotten by hand.

    The background is in the key as its size and mtime rather than a content hash: base.mp4 is
    written once per build and never touched in place, and hashing 60 MB per call is wasted time.
    """
    try:
        st = os.stat(os.path.join(parts, 'base.mp4'))
    except OSError:
        return 'nobase'
    body = json.dumps(encode, sort_keys=True, default=str)
    return hashlib.sha1(('%d-%d-%s' % (st.st_size, int(st.st_mtime), body)).encode()).hexdigest()[:10]


# Kept for callers that only want the background's identity; the name is made above.
def base_stamp(parts, encode=''):
    return segment_stamp(parts, background_only=encode)


def render_split(parts, out, T, seg=30.0, fps=30, crf=22, bitrate=None, audio_bitrate='128k',
                 channels=2, budget=None):
    """Render in segments small enough for a one-call time budget, then join them losslessly.

    A single ffmpeg pass over a 13-minute surah runs far past the time one tool call is allowed,
    and a killed render leaves a file that looks finished and is not. Each segment is short, the
    audio is normalised once, and the segments are joined with -c copy, so the result is the same
    encode a single pass would have made.

    `budget` is seconds of wall clock this call may spend. Segments already finished are reused,
    so a render that needs more time than one call allows simply continues where it stopped on the
    next call, and the pieces are joined only once every segment is on disk.
    """
    if T <= 1.0:
        raise ValueError(f'refusing to render {T:.2f}s of video')
    fade_in = lead_fade()
    norm = normalize_audio(parts, channels=channels)
    # Every knob that changes the pixels or the samples names the segment. This dict is the one
    # place a new knob belongs; segment_stamp() reads it, so the name cannot drift from the encode.
    enc = dict(total=round(T, 3), seg=seg, fps=fps, crf=crf, bitrate=bitrate,
               audio_bitrate=audio_bitrate, channels=channels, fade_in=fade_in)
    stamp = segment_stamp(parts, **enc)
    v = ['-c:v', 'libx264', '-preset', 'veryfast']
    if bitrate:
        v += ['-b:v', bitrate, '-maxrate', bitrate, '-bufsize', '600k', '-r', str(fps)]
    else:
        v += ['-crf', str(crf)]
    started = time.time()
    segs, t0, i = [], 0.0, 0
    while t0 < T - 1e-3:
        dur = min(seg, T - t0)
        lp = os.path.join(parts, '_seg%02d_%s.txt' % (i, stamp))
        sp = os.path.join(parts, '_seg%02d_%s.mp4' % (i, stamp))
        if os.path.exists(sp):
            try:
                done = abs(duration(sp) - dur) < 0.35
            except Exception:
                # A segment cut short by a killed run is not a finished segment. ffprobe cannot
                # read it, and trusting the file because it exists stopped every resume on the
                # same truncated file: the Dec 11 Kahf build died four times on _seg03.mp4.
                print('segment %d is unreadable - rebuilding it' % i, flush=True)
                done = False
            if done:
                print('segment %d already rendered' % i, flush=True)
                segs.append(sp)
                t0 += dur
                i += 1
                continue
        if budget and time.time() - started > budget:
            print('budget reached after %d segment(s); %d of %.1f s rendered, run again to continue'
                  % (i, t0, T), flush=True)
            return None
        slice_list(parts, t0, t0 + dur, lp)
        last = t0 + dur >= T - 1e-3
        fout = max(T - 1.0, 0.5) - t0 if last else None
        cmd = (['ffmpeg', '-y', '-v', 'error',
                '-ss', '%.3f' % t0, '-stream_loop', '-1', '-i', os.path.join(parts, 'base.mp4'),
                '-loop', '1', '-i', os.path.join(parts, 'mask.png'),
                '-f', 'concat', '-safe', '0', '-i', lp,
                '-ss', '%.3f' % t0, '-i', norm,
                '-filter_complex', _seg_filter(dur, fps, fade_in if t0 == 0 else None, fout),
                '-map', '[v]', '-map', '[au]'] + v +
               ['-c:a', 'aac', '-b:a', audio_bitrate, '-ar', '44100', '-ac', str(channels),
                '-t', '%.3f' % dur, sp])
        subprocess.run(cmd, check=True)
        segs.append(sp)
        t0 += dur
        i += 1
    lst = os.path.join(parts, '_segs.txt')
    with open(lst, 'w', encoding='utf-8') as fh:
        for sp in segs:
            fh.write("file '%s'\n" % os.path.basename(sp))
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', '-movflags', '+faststart', out], check=True)
    for sp in segs + [lst]:
        try:
            os.remove(sp)
        except OSError:
            pass
    for j in range(len(segs)):
        try:
            os.remove(os.path.join(parts, '_seg%02d_%s.txt' % (j, stamp)))
        except OSError:
            pass
    return out


def render(parts, out, T, fps=30, crf=22, bitrate=None, audio_bitrate='128k',
           channels=2, dry_run=False):
    if T <= 1.0:
        raise ValueError(f'refusing to render {T:.2f}s of video')
    cmd = build_cmd(parts, out, T, fps, crf, bitrate, audio_bitrate, channels)
    if dry_run:
        print(' '.join(cmd))
        return out
    subprocess.run(cmd, check=True)
    return out


def duration(path):
    return float(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path]))


def verify(out, T, tolerance=0.35):
    """A short render used to slip through silently; this makes it loud."""
    d = duration(out)
    if d < T - tolerance:
        raise RuntimeError(f'render is {d:.2f}s but the audio is {T:.2f}s: {out}')
    return d


def gate(out, samples=40):
    """Readability gate: white Arabic must stay readable over every background."""
    r = subprocess.run([sys.executable, os.path.join(HERE, 'check_readability.py'),
                        out, str(samples)], capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        raise RuntimeError('readability gate failed: ' + out)
    return True


def summary(out, T, ids=None, fps=30):
    return json.dumps({'out': out, 'seconds': round(T, 2), 'bytes': os.path.getsize(out),
                       'mb': round(os.path.getsize(out) / 1048576, 1), 'fps': fps,
                       'clips': ids}, ensure_ascii=False)


if __name__ == '__main__':
    # usage: render.py PARTS OUT SECONDS [FPS] [--split SEG] [--budget SECONDS] [--crf N]
    #   --split renders in segments and resumes: run it again until it prints the summary.
    a = sys.argv
    parts, out, T = a[1], a[2], float(a[3])
    fps = int(a[4]) if len(a) > 4 and not a[4].startswith('--') else 30
    def opt(name, default=None, cast=float):
        return cast(a[a.index(name) + 1]) if name in a else default
    if '--split' in a:
        seg = opt('--split', 30.0)
        budget = opt('--budget')
        crf = opt('--crf', 22, int)
        res = render_split(parts, out, T, seg=seg, fps=fps, crf=crf, budget=budget)
        if res is None:
            sys.exit(3)
    else:
        render(parts, out, T, fps=fps)
    print(summary(out, verify(out, T), None, fps))
