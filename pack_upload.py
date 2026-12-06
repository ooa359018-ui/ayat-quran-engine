# Browser-upload copy of a long video.
#
#   python3 pack_upload.py MASTER.mp4 OUT.mp4 [--target-mb 22] [--max-mb 25] [--width 768] [--height 432]
#
# The noon long ships as a second, smaller encode because the in-page browser upload caps
# well below TikTok's own limit (preflight.BROWSER_MB_CAP). Until now that encode existed
# only as one line inside render_kahf.sh, so every new surah meant retyping an ffmpeg
# command and hoping the bitrate maths still fit. This does the maths from the target size
# and refuses to hand back a file that is over the cap, the wrong shape, or shorter than the
# master it came from - a truncated upload copy plays and looks fine until the last ayah.
import json, os, subprocess, sys

# Main, Dec 6: the recitation is the product and the picture is the wrapper. So the audio rate is
# chosen FIRST and the canvas and video bitrate give way to it - 96 kbps mono wherever the size cap
# allows, never below 64. Before this, the packer spent 34 kbps on audio to buy a bigger canvas,
# which is the trade backwards: the Yasin long went out at 48 kbps to pay for 768x432.
AUDIO_TARGET_KBPS = 96
AUDIO_FLOOR_KBPS = 64
# Main's rule, Dec 5: past about 140 kbps video the bits buy almost nothing and the canvas decides
# sharpness (Ta-Ha measured 0.9926 SSIM at 300 kbps against 0.9890 at 67). Below the floor the
# glyphs go soft, so the canvas steps down before the video rate does.
VIDEO_FLOOR_KBPS = 60
# Main, Dec 6: "the video rate should be whatever the proven cap allows after the audio floor and
# container overhead, not a number someone typed". A hard ceiling of 140 kbps meant every long threw
# away the rest of the size budget: at 25 MB, 60 MB, 100 MB and the 152.5 MB the transport proved,
# budget() returned the same 768x432 at 140 kbps. There is no ceiling constant any more. The rate is
# what the cap pays for, bounded only by the master's own rate, because paying for bits the source
# does not have is the same waste in the other direction.
OVERHEAD_FRACTION = 0.02      # container and muxing; measured, not guessed
MIN_BPP = 0.0105              # video bits per pixel per frame, the point where glyph edges go soft
FPS = 24
# 16:9 at each step, largest first. The old 640x346 was not 16:9 at all (1.85:1), so every pack made
# with it was slightly squashed; 640x360 is the same width and the right shape.
SHAPES = ((1024, 576), (960, 540), (864, 486), (768, 432), (640, 360), (512, 288))


def probe(path):
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path],
        capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    v = next(s for s in d['streams'] if s['codec_type'] == 'video')
    a = [s for s in d['streams'] if s['codec_type'] == 'audio']
    return {
        'duration': float(d['format']['duration']),
        'bytes': int(d['format']['size']),
        'width': int(v['width']),
        'height': int(v['height']),
        'audio': bool(a),
        'channels': int(a[0]['channels']) if a else 0,
        'video_kbps': int(int(v['bit_rate']) / 1000) if v.get('bit_rate') else None,
    }


# Main, Dec 6: "Make 120 MB the standing target for every long, expressed as a fraction of the
# proven ceiling rather than a typed number: use 80% of whatever transport last proved, and let
# budget() turn that into a rate." The reason is the bad day: 144 MB was 99% of the proven ceiling,
# and a failed daily upload costs a slot. 80% leaves room, and the picture difference after YouTube's
# own re-encode is invisible. If a large upload fails once, the next day's target drops to 60%.
LONG_TARGET_FRACTION = 0.80
LONG_FALLBACK_FRACTION = 0.60
TRANSPORT = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'transport_result.json')


def proven_ceiling_bytes():
    """The largest single upload transport has actually carried, or None when nothing is proven."""
    try:
        d = json.load(open(TRANSPORT, encoding='utf-8'))
    except Exception:
        return None
    if not d.get('ok'):
        return None
    n = d.get('bytes')
    return int(n) if isinstance(n, (int, float)) and n > 0 else None


def long_target_mb(fallback=False):
    """The standing target for a long, in decimal MB: a fraction of what transport proved.

    Never a typed number, so the target follows the evidence: prove a bigger upload and every long
    gets it, on the next pack, with no edit here.
    """
    n = proven_ceiling_bytes()
    if not n:
        return None
    frac = LONG_FALLBACK_FRACTION if fallback else LONG_TARGET_FRACTION
    return round(n * frac / 1e6, 1)


def shape_for(video_kbps, src_w=None, src_h=None):
    """The largest 16:9 canvas this video rate can carry, inside the master's own size.

    MIN_BPP is the calibration that was already implicit in the old constants: 768x432 at 90 kbps
    and 640x360 at 60 kbps are both about 0.011 bits per pixel per frame. Choosing the canvas from
    the rate that was actually paid for keeps that relationship at every size of cap instead of
    only at the two the ladder was tuned on.
    """
    room = max(1.0, video_kbps * 1000.0 / (FPS * MIN_BPP))
    shapes = [sh for sh in SHAPES
              if (not src_w or sh[0] <= src_w) and (not src_h or sh[1] <= src_h)]
    if not shapes:
        shapes = [SHAPES[-1]]
    for w, h in shapes:
        if w * h <= room:
            return w, h
    return shapes[-1]


def budget(duration_s, target_mb, src=None):
    """(audio_kbps, video_kbps, width, height): the audio first, then whatever the cap pays for.

    `src` is probe()'s dict when the master is known: its own video rate and its own size bound the
    plan, because encoding above the source's rate spends bytes on nothing and a canvas larger than
    the master is upscaling. Without it the plan is bounded by the cap alone.
    """
    if duration_s <= 0:
        raise SystemExit('pack_upload: master has no duration')
    # Decimal MB, the same unit the board and the browser cap use. This packed to MiB and
    # reported MiB while slot.py refused the result as 25.3 MB: two units, one cap.
    total_kbps = (target_mb * 1000000.0 * 8) / duration_s / 1000
    overhead = max(4.0, total_kbps * OVERHEAD_FRACTION)
    room = total_kbps - overhead
    audio = AUDIO_TARGET_KBPS if room - AUDIO_TARGET_KBPS >= VIDEO_FLOOR_KBPS else AUDIO_FLOOR_KBPS
    video = max(1, int(room - audio))
    src_w = src_h = None
    if src:
        srck = src.get('video_kbps') or 0
        if srck > 0:
            video = min(video, int(srck))
        src_w, src_h = src.get('width'), src.get('height')
    w, h = shape_for(video, src_w, src_h)
    return audio, video, w, h


def pack(src, out, target_mb=None, max_mb=25.0, width=None, height=None, preset='medium'):
    info = probe(src)
    # A target that is not given is the cap: the whole point of the ceiling fix is that the proven
    # cap, not a default, decides the plan.
    target_mb = float(target_mb or max_mb)
    audio_kbps, kbps, plan_w, plan_h = budget(info['duration'], target_mb, info)
    width, height = (width or plan_w), (height or plan_h)
    if info['duration'] > 240:
        # One core: a single pass over a long master outlives a tool call and restarts from zero
        # every time it is killed. pack_chunked.py does the same encode in resumable slices.
        print('pack_upload: %.0f s master - a single pass here outlives one tool call on this box; '
              'pack_chunked.py encodes the same file in resumable slices' % info['duration'],
              file=sys.stderr)
    if audio_kbps < AUDIO_TARGET_KBPS or kbps < VIDEO_FLOOR_KBPS:
        # The line Main asked for: say when the cap, not the source, decided the numbers.
        print('pack_upload: the %.0f MB cap forced this pack to %d kbps audio and %d kbps video '
              'at %dx%d for %.0f s' % (target_mb, audio_kbps, kbps, width, height,
                                       info['duration']), file=sys.stderr)
    tmp = out + '.part.mp4'
    if os.path.exists(tmp):
        os.remove(tmp)
    cmd = ['ffmpeg', '-y', '-v', 'error', '-i', src,
           '-vf', 'scale=%d:%d,fps=24' % (width, height),
           '-c:v', 'libx264', '-preset', preset,
           '-b:v', '%dk' % kbps, '-maxrate', '%dk' % int(kbps * 1.4),
           '-bufsize', '%dk' % (kbps * 4),
           # Mono AAC at this rate can overshoot the ceiling: the Dec 8 Al-Waqiah copy measured
           # +0.7 dBTP against a master that peaks at -4.5, which clips on a phone speaker. The
           # limiter sits before the encoder with 3 dB of headroom so the lossy step has somewhere
           # to overshoot into; it touches nothing below -3 dBFS, so the recitation is unchanged.
           '-af', 'alimiter=limit=0.708:level=0',
           '-c:a', 'aac', '-b:a', '%dk' % audio_kbps, '-ac', '1',
           '-movflags', '+faststart', tmp]
    subprocess.run(cmd, check=True)
    got = probe(tmp)
    problems = []
    if got['bytes'] > max_mb * 1000000.0:
        problems.append('%.1f MB is over the %.0f MB cap' % (got['bytes'] / 1e6, max_mb))
    if (got['width'], got['height']) != (width, height):
        problems.append('shape came out %dx%d' % (got['width'], got['height']))
    if got['duration'] < info['duration'] - 0.25:
        problems.append('%.2f s of a %.2f s master' % (got['duration'], info['duration']))
    if problems:
        os.remove(tmp)
        raise SystemExit('pack_upload: refused - ' + '; '.join(problems))
    os.replace(tmp, out)
    return {'out': out, 'mb': round(got['bytes'] / 1e6, 2), 'seconds': round(got['duration'], 2),
            'shape': '%dx%d' % (got['width'], got['height']), 'video_kbps': kbps,
            'audio_kbps': audio_kbps, 'from_mb': round(info['bytes'] / 1e6, 1)}


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opt = {k: v for k, v in (a.lstrip('-').split('=', 1) for a in sys.argv[1:] if a.startswith('--') and '=' in a)}
    if len(args) < 2:
        raise SystemExit('usage: python3 pack_upload.py MASTER.mp4 OUT.mp4 [--max-mb=25] [--width=640] [--height=346]')
    print(json.dumps(pack(args[0], args[1], opt.get('target-mb'),
                          float(opt.get('max-mb', 25.0)),
                          int(opt['width']) if 'width' in opt else None,
                          int(opt['height']) if 'height' in opt else None,
                          opt.get('preset', 'medium'))))
