# Chunked browser-upload copy: the same maths as pack_upload.py, encoded in slices so a build that
# cannot fit one tool call still finishes. Each slice is a pure function of the master and is kept,
# so a killed run resumes. Audio is encoded once and muxed at the end, so slicing the video can
# never shift the recitation.
#
#   python3 pack_chunked.py MASTER.mp4 OUT.mp4 [--target-mb=22] [--budget=90] [--nchunks=6]
#   python3 pack_chunked.py MASTER.mp4 OUT.mp4 --audio-master /path/norm.wav
#
# Dec 6: this file had drifted two ways and could not run at all.
#   - It imported `video_kbps` from pack_upload, which does not exist (the function there is
#     `budget`), so every call died on ImportError before touching a frame. The one tool that can
#     pack a 13-minute master on this 1-core box was therefore dead, and the noon long kept
#     shipping the older pack.
#   - Its constants were the trade Main reversed: 34 kbps audio to buy 640x346, which is not even
#     16:9. The audio rate is now chosen first by pack_upload.budget (96 kbps, floor 64) and the
#     canvas and video rate give way, exactly like the single-pass packer.
# A render master here is video-only (base.mp4 has no audio stream), so the audio comes from the
# sibling norm.wav unless --audio-master names another file.
import json, math, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pack_upload import probe, budget, proven_ceiling_bytes

PRESET = 'medium'
AUDIO_FLOOR_KBPS = 64


def duration_of(path):
    """Length of any media file, including an audio-only master (probe() insists on a video)."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return float((r.stdout or '').strip())
    except ValueError:
        raise SystemExit('pack_chunked: cannot read the duration of %s' % path)


def workdir(src):
    d = os.path.splitext(src)[0] + '_pack'
    os.makedirs(d, exist_ok=True)
    return d


def audio_source(src, given=None):
    """Where the recitation comes from: the master's own audio, else the sibling wav."""
    if given:
        return given
    if probe(src)['audio']:
        return src
    folder = os.path.dirname(os.path.abspath(src))
    for name in ('norm.wav', 'audio.wav'):
        p = os.path.join(folder, name)
        if os.path.exists(p) and os.path.getsize(p) > 10000:
            return p
    raise SystemExit('pack_chunked: %s has no audio and there is no norm.wav or audio.wav beside it'
                     % src)


def audio(src, d, kbps, given=None):
    a = f'{d}/audio_{kbps}k.m4a'
    if os.path.exists(a) and os.path.getsize(a) > 1000:
        return a
    # The same limiter as pack_upload: a loud recitation overshoots the AAC ceiling on its own, and
    # the limiter sits before the encoder with 3 dB of headroom. It touches nothing below -3 dBFS.
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', audio_source(src, given), '-vn',
                    '-af', 'alimiter=limit=0.708:level=0',
                    '-c:a', 'aac', '-b:a', f'{kbps}k', '-ac', '1', a], check=True)
    return a


def chunk(src, d, i, t0, dur, kbps, w, h):
    # The bitrate AND the shape are part of the name. Without the bitrate a repack at a different
    # target reused the previous target's slices and produced a file that was the old quality under
    # the new size; without the shape the same trap applies to the canvas.
    c = f'{d}/v{i}_{kbps}k_{w}x{h}.mp4'
    if os.path.exists(c) and os.path.getsize(c) > 10000:
        return c
    tmp = c + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{t0:.3f}', '-t', f'{dur:.3f}',
                    '-i', src, '-an', '-vf', f'scale={w}:{h},fps=24',
                    '-c:v', 'libx264', '-preset', PRESET, '-b:v', f'{kbps}k',
                    '-maxrate', f'{int(kbps * 1.4)}k', '-bufsize', f'{kbps * 4}k',
                    '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, c)
    return c


def streams(path):
    """(video kbps, audio kbps, width, height) as the encoded file actually came out."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json',
                        '-show_format', '-show_streams', path], capture_output=True, text=True)
    try:
        d = json.loads(r.stdout or '{}')
    except ValueError:
        return None, None, None, None
    v = next((s for s in d.get('streams', []) if s.get('codec_type') == 'video'), {})
    a = next((s for s in d.get('streams', []) if s.get('codec_type') == 'audio'), {})

    def kbps(s):
        try:
            return int(s.get('bit_rate', 0)) / 1000.0
        except (TypeError, ValueError):
            return None
    return kbps(v), kbps(a), v.get('width'), v.get('height')


def word_frames(path, n=8):
    """How many sampled frames carry a near-white word. Zero means the wrong master."""
    import check_readability as cr
    d = cr.dur(path)
    crop = cr.band(path)
    got = 0
    for i in range(n):
        st = cr.stats(path, d * (i + 0.5) / n, crop)
        if st and st[2] >= cr.MIN_TEXT:
            got += 1
    return got


def pin_plan(kbps, w, h, video_kbps=None, width=None, height=None):
    """The plan a caller pinned, or the one the cap and the master agreed on.

    budget() clamps the video rate to the master's OWN stream rate, and shape_for() then picks the
    largest 16:9 canvas that rate pays for. On a mostly-static master carrying white text ffprobe
    reports a low rate (Ta-Ha 720, Dec 8: ~159 kbps), so a 140 MB target on a 29-minute long bought
    1024x576 and the 720 render would have shipped as 576. The clamp is there to stop paying for
    upscaling, not to overrule a caller who knows the canvas is the point, so a caller may pin the
    rate, the shape, or both. Nothing else moves: the size cap and every gate still run on the
    result. No pin means exactly the old behaviour.
    """
    if video_kbps:
        kbps = int(video_kbps)
    if width and height:
        w, h = int(width), int(height)
    return kbps, w, h


def plan(src, target_mb):
    info = probe(src)
    a_kbps, v_kbps, w, h = budget(info['duration'], target_mb, info)
    return info, a_kbps, v_kbps, w, h


def main(src, out, target_mb=22.0, budget_s=None, nchunks=None, audio_master=None,
         video_kbps=None, width=None, height=None):
    info, a_kbps, kbps, w, h = plan(src, target_mb)
    kbps, w, h = pin_plan(kbps, w, h, video_kbps, width, height)
    T = info['duration']
    # A slice is a unit of work that fits one tool call on one core: about two minutes of content.
    n = nchunks or max(3, int(math.ceil(T / 120.0)))
    d = workdir(src)
    print('pack_chunked: %.1f MB target -> %d kbps audio + %d kbps video at %dx%d for %.0f s, '
          '%d slice(s)' % (target_mb, a_kbps, kbps, w, h, T, n), flush=True)
    if a_kbps < 96 or kbps < 90:
        print('pack_chunked: the %.0f MB cap, not the source, decided these numbers '
              '(audio %d, video %d)' % (target_mb, a_kbps, kbps), flush=True)
    a_src = audio_source(src, audio_master)
    a = audio(src, d, a_kbps, audio_master)
    # A render master and its recitation need not be the same length: Yasin's base.mp4 runs 800.0 s
    # and norm.wav 798.0 s, and the mux takes the shorter one. Grading the result against the video
    # master refused a perfect pack for 2 s that were never in the recitation. The reference is
    # whichever of the two ends first, and a video longer than its audio is the only real fault.
    a_dur = duration_of(a_src)
    expect = min(T, a_dur)
    if a_dur < T - 0.25:
        print('pack_chunked: the recitation is %.1f s and the picture %.1f s, so the copy is %.1f s'
              % (a_dur, T, expect), flush=True)
    share = T / n
    import time
    t_start = time.time()
    done = []
    for i in range(n):
        t0 = i * share
        dur = min(share, T - t0)
        c = f'{d}/v{i}_{kbps}k_{w}x{h}.mp4'
        if budget_s is not None and time.time() - t_start > budget_s and not os.path.exists(c):
            print('budget reached; slices done: %d/%d (re-run to continue)' % (len(done), n), flush=True)
            return None
        done.append(chunk(src, d, i, t0, dur, kbps, w, h))
        print('slice %d/%d ready (%.1f + %.1f s)' % (i + 1, n, t0, dur), flush=True)
    lst = f'{d}/list_{kbps}k_{w}x{h}.txt'
    # Absolute paths: ffmpeg resolves a concat entry relative to the LIST's directory, and the
    # list lives inside the pack dir while the entries were written relative to the build dir, so
    # every entry became small_pack/small_pack/vN... and the concat died with exit 254 after all
    # five slices had encoded. Absolute paths are the same from anywhere.
    open(lst, 'w').write(''.join("file '%s'\n" % os.path.abspath(c) for c in done))
    vid = f'{d}/video_{kbps}k_{w}x{h}.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', vid], check=True)
    tmp = out + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', vid, '-i', a, '-map', '0:v:0',
                    '-map', '1:a:0', '-c', 'copy', '-movflags', '+faststart', '-shortest', tmp],
                   check=True)
    got = probe(tmp)
    got_v, got_a, got_w, got_h = streams(tmp)
    probs = []
    if got_v is not None and got_v < kbps * 0.8:
        probs.append('video came out at %.0f kbps against a %.0f kbps target: the slices are '
                     'stale, delete %s and run again' % (got_v, kbps, d))
    if got_a is None:
        probs.append('no audio stream: the recitation is missing')
    elif got_a < AUDIO_FLOOR_KBPS:
        probs.append('audio came out at %.0f kbps, under the %d kbps floor'
                     % (got_a, AUDIO_FLOOR_KBPS))
    # The cap is what transport has actually carried, not a typed 25 MB: Main, Dec 6, the proven
    # ceiling decides, and the target is 80% of it so a bad day does not cost a slot.
    cap_mb = (proven_ceiling_bytes() or 25000000) / 1e6
    if got['bytes'] > cap_mb * 1000000.0:
        probs.append('%.1f MB is over the proven %.1f MB cap' % (got['bytes'] / 1e6, cap_mb))
    if (got_w, got_h) != (w, h):
        probs.append('shape came out %sx%s' % (got_w, got_h))
    if got['duration'] < expect - 0.25:
        probs.append('%.2f s of the %.2f s this copy should run' % (got['duration'], expect))
    # A pack from the wrong master looks perfect - right shape, right length, right size - and has
    # no words on it at all. base.mp4 in a render folder is the background plate (988x534, video
    # only): packing it on Dec 6 produced a 24 MB film of trees, and only a frame grab caught it.
    # So the output is graded for the thing that matters: a frame has to carry a word.
    # Half, not "any": the plate scored 1 frame in 6 on a bright patch of sky, so "no words at all"
    # would have waved it through. The rendered pack scores every frame.
    words, sampled = word_frames(tmp, 8), 8
    if words < sampled * 0.5:
        probs.append('only %d of %d sampled frames carry a word: this master is a background '
                     'plate, not the rendered video - point the packer at small.mp4 or the '
                     'previous upload copy' % (words, sampled))
    if probs:
        os.remove(tmp)
        raise SystemExit('pack_chunked: refused - ' + '; '.join(probs))
    os.replace(tmp, out)
    print(json.dumps({'out': out, 'mb': round(got['bytes'] / 1e6, 2),
                      'seconds': round(got['duration'], 2), 'audio_kbps': round(got_a, 1),
                      'video_kbps': round(got_v, 1) if got_v else None,
                      'shape': '%dx%d' % (got_w, got_h)}), flush=True)
    return out


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opt = {k: v for k, v in (a.lstrip('-').split('=', 1) for a in sys.argv[1:]
                             if a.startswith('--') and '=' in a)}
    if len(args) < 2:
        raise SystemExit('usage: python3 pack_chunked.py MASTER.mp4 OUT.mp4 '
                         '[--target-mb=22] [--budget=90] [--nchunks=6] [--audio-master=FILE] '
                         '[--video-kbps=N --width=W --height=H]')
    main(args[0], args[1], float(opt.get('target-mb', 22.0)),
         float(opt['budget']) if 'budget' in opt else None,
         int(opt['nchunks']) if 'nchunks' in opt else None,
         opt.get('audio-master'),
         int(opt['video-kbps']) if 'video-kbps' in opt else None,
         int(opt['width']) if 'width' in opt else None,
         int(opt['height']) if 'height' in opt else None)
