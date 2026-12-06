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
VIDEO_CEIL_KBPS = 140
VIDEO_FLOOR_KBPS = 60
# 16:9 at each step. The old 640x346 was not 16:9 at all (1.85:1), so every pack made with it was
# slightly squashed; 640x360 is the same width and the right shape.
SHAPES = ((768, 432), (640, 360), (512, 288))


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
    }


def budget(duration_s, target_mb):
    """(audio_kbps, video_kbps, width, height): the audio is chosen before the picture.

    Returns the plan for one pack. The audio rate is decided first and never drops below the floor
    to pay for a bigger canvas; if the cap cannot cover the audio floor plus a legible video rate,
    the canvas steps down instead, and pack() says so out loud rather than hiding it.
    """
    if duration_s <= 0:
        raise SystemExit('pack_upload: master has no duration')
    # Decimal MB, the same unit the board and the browser cap use. This packed to MiB and
    # reported MiB while slot.py refused the result as 25.3 MB: two units, one cap.
    total_kbps = (target_mb * 1000000.0 * 8) / duration_s / 1000
    audio = AUDIO_TARGET_KBPS if total_kbps - AUDIO_TARGET_KBPS >= VIDEO_FLOOR_KBPS else AUDIO_FLOOR_KBPS
    video = int(min(VIDEO_CEIL_KBPS, max(1, total_kbps - audio)))
    if video >= 90:
        w, h = SHAPES[0]
    elif video >= VIDEO_FLOOR_KBPS:
        w, h = SHAPES[1]
    else:
        w, h = SHAPES[2]
    return audio, video, w, h


def pack(src, out, target_mb=8.0, max_mb=25.0, width=None, height=None, preset='medium'):
    info = probe(src)
    audio_kbps, kbps, plan_w, plan_h = budget(info['duration'], target_mb)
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
    print(json.dumps(pack(args[0], args[1], float(opt.get('target-mb', 8.0)),
                          float(opt.get('max-mb', 25.0)),
                          int(opt['width']) if 'width' in opt else None,
                          int(opt['height']) if 'height' in opt else None,
                          opt.get('preset', 'medium'))))
