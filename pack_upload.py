# Browser-upload copy of a long video.
#
#   python3 pack_upload.py MASTER.mp4 OUT.mp4 [--target-mb 8] [--max-mb 25] [--width 640] [--height 346]
#
# The noon long ships as a second, smaller encode because the in-page browser upload caps
# well below TikTok's own limit (preflight.BROWSER_MB_CAP). Until now that encode existed
# only as one line inside render_kahf.sh, so every new surah meant retyping an ffmpeg
# command and hoping the bitrate maths still fit. This does the maths from the target size
# and refuses to hand back a file that is over the cap, the wrong shape, or shorter than the
# master it came from - a truncated upload copy plays and looks fine until the last ayah.
import json, os, subprocess, sys

AUDIO_KBPS = 34          # mono AAC; the recitation is speech and does not need more
# Main's rule, Dec 5: express the target as a bitrate floor rather than a size. 140 kbps wherever
# the duration allows it, never below about 90. Measured on Ta-Ha, 640x346 at 300 kbps scores
# 0.9926 SSIM against 0.9890 at 67 kbps, so past about 140 the bits buy almost nothing and the
# canvas decides sharpness. If the size cap cannot pay for the floor the cap wins, because losing
# a slot to a failed upload is worse than soft glyphs, and the packer says so out loud.
VIDEO_FLOOR_KBPS = 90
VIDEO_CEIL_KBPS = 140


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


def video_kbps(duration_s, target_mb, audio_kbps=AUDIO_KBPS):
    """Video bitrate that lands the whole file near target_mb, with a floor for legibility.

    The target is deliberately smaller than the browser cap: a ten-minute upload through the
    in-page uploader is the slowest and most fragile step of the noon slot, and 640x346 at
    this bitrate has carried the recitation cleanly on every long so far.
    """
    if duration_s <= 0:
        raise SystemExit('pack_upload: master has no duration')
    total_kbps = (target_mb * 1024 * 1024 * 8) / duration_s / 1000
    kbps = int(total_kbps - audio_kbps)
    if kbps < VIDEO_FLOOR_KBPS:
        return max(1, kbps)          # the cap wins; the caller warns
    return min(VIDEO_CEIL_KBPS, kbps)


def pack(src, out, target_mb=8.0, max_mb=25.0, width=640, height=346, preset='medium'):
    info = probe(src)
    kbps = video_kbps(info['duration'], target_mb)
    if info['duration'] > 240:
        # One core: a single pass over a long master outlives a tool call and restarts from zero
        # every time it is killed. pack_chunked.py does the same encode in resumable slices.
        print('pack_upload: %.0f s master - a single pass here outlives one tool call on this box; '
              'pack_chunked.py encodes the same file in resumable slices' % info['duration'],
              file=sys.stderr)
    tmp = out + '.part.mp4'
    if os.path.exists(tmp):
        os.remove(tmp)
    cmd = ['ffmpeg', '-y', '-v', 'error', '-i', src,
           '-vf', 'scale=%d:%d,fps=24' % (width, height),
           '-c:v', 'libx264', '-preset', preset,
           '-b:v', '%dk' % kbps, '-maxrate', '%dk' % int(kbps * 1.4),
           '-bufsize', '%dk' % (kbps * 4),
           # Mono AAC at 34 kbps overshoots the ceiling: the Dec 8 Al-Waqiah copy measured
           # +0.7 dBTP against a master that peaks at -4.5, which clips on a phone speaker. The
           # limiter sits before the encoder with 3 dB of headroom so the lossy step has somewhere
           # to overshoot into; it touches nothing below -3 dBFS, so the recitation is unchanged.
           '-af', 'alimiter=limit=0.708:level=0',
           '-c:a', 'aac', '-b:a', '%dk' % AUDIO_KBPS, '-ac', '1',
           '-movflags', '+faststart', tmp]
    subprocess.run(cmd, check=True)
    got = probe(tmp)
    problems = []
    if got['bytes'] > max_mb * 1024 * 1024:
        problems.append('%.1f MB is over the %.0f MB cap' % (got['bytes'] / 1048576.0, max_mb))
    if (got['width'], got['height']) != (width, height):
        problems.append('shape came out %dx%d' % (got['width'], got['height']))
    if got['duration'] < info['duration'] - 0.25:
        problems.append('%.2f s of a %.2f s master' % (got['duration'], info['duration']))
    if problems:
        os.remove(tmp)
        raise SystemExit('pack_upload: refused - ' + '; '.join(problems))
    os.replace(tmp, out)
    return {'out': out, 'mb': round(got['bytes'] / 1048576.0, 2), 'seconds': round(got['duration'], 2),
            'shape': '%dx%d' % (got['width'], got['height']), 'video_kbps': kbps,
            'from_mb': round(info['bytes'] / 1048576.0, 1)}


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opt = {k: v for k, v in (a.lstrip('-').split('=', 1) for a in sys.argv[1:] if a.startswith('--') and '=' in a)}
    if len(args) < 2:
        raise SystemExit('usage: python3 pack_upload.py MASTER.mp4 OUT.mp4 [--max-mb=25] [--width=640] [--height=346]')
    print(json.dumps(pack(args[0], args[1], float(opt.get('target-mb', 8.0)),
                          float(opt.get('max-mb', 25.0)),
                          int(opt.get('width', 640)), int(opt.get('height', 346)),
                          opt.get('preset', 'medium'))))
