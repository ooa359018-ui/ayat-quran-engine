# Pre-upload check: duration, size and stream sanity per platform.
#   python3 check_video.py FILE.mp4 [--platform youtube|tiktok|x|threads|pinterest] [--max-min N] [--max-mb N]
#                                     [--aspect vertical|landscape|any]
# Limits are the ones we have actually seen accepted, with headroom:
#   youtube   720 min / 256 GB  (a 37-min 24 MB file uploaded fine on Dec 5)
#   tiktok     60 min / 2 GB    (12-min parts accepted)
#   x          15 min / 512 MB  (12-min part accepted)
#   threads     5 min / 1 GB
#   pinterest   5 min / 200 MB  (300 s hard cap)
# Exit 0 = ok, 1 = over a limit or a broken file.
import json, os, subprocess, sys

LIMITS = {
    'youtube': (720.0, 256 * 1024),
    'tiktok': (60.0, 2000.0),
    'x': (15.0, 512.0),
    'threads': (5.0, 1024.0),
    'pinterest': (5.0, 200.0),
}


def probe(f):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-print_format', 'json',
                                   '-show_format', '-show_streams', f])
    return json.loads(out)


ASPECTS = ('any', 'vertical', 'landscape')


def main(argv):
    args, plat, max_min, max_mb, aspect = [], 'youtube', None, None, 'any'
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == '--platform' and i + 1 < len(argv):
            plat = argv[i + 1]; i += 2; continue
        if a.startswith('--platform='):
            plat = a.split('=', 1)[1]; i += 1; continue
        if a == '--max-min' and i + 1 < len(argv):
            max_min = float(argv[i + 1]); i += 2; continue
        if a == '--max-mb' and i + 1 < len(argv):
            max_mb = float(argv[i + 1]); i += 2; continue
        if a == '--aspect' and i + 1 < len(argv):
            aspect = argv[i + 1]; i += 2; continue
        if a.startswith('--aspect='):
            aspect = a.split('=', 1)[1]; i += 1; continue
        args.append(a); i += 1
    if not args:
        print('usage: check_video.py FILE.mp4 [--platform P] [--max-min N] [--max-mb N]')
        return 2
    f = args[0]
    if plat not in LIMITS:
        print('unknown platform', plat, 'choose from', ', '.join(LIMITS)); return 2
    if aspect not in ASPECTS:
        print('unknown aspect', aspect, 'choose from', ', '.join(ASPECTS)); return 2
    lim_min, lim_mb = LIMITS[plat]
    max_min = lim_min if max_min is None else max_min
    max_mb = lim_mb if max_mb is None else max_mb
    if not os.path.exists(f):
        print('MISSING', f); return 1
    info = probe(f)
    dur = float(info['format'].get('duration') or 0)
    mb = os.path.getsize(f) / 1048576
    kinds = [s['codec_type'] for s in info.get('streams', [])]
    vs = next((s for s in info.get('streams', []) if s['codec_type'] == 'video'), {})
    w, h = int(vs.get('width') or 0), int(vs.get('height') or 0)
    print('%s: %.2f min, %.1f MB, %dx%d, streams=%s' % (f, dur / 60, mb, w, h, ','.join(kinds)))
    problems = []
    if dur <= 0:
        problems.append('duration is zero (container may be broken)')
    if dur / 60 > max_min:
        problems.append('over %s limit: %.1f > %.0f min' % (plat, dur / 60, max_min))
    if mb > max_mb:
        problems.append('over %s limit: %.1f > %.0f MB' % (plat, mb, max_mb))
    if 'video' not in kinds:
        problems.append('no video stream')
    if 'audio' not in kinds:
        problems.append('no audio stream (a silent upload is a silent failure)')
    # A 16:9 file is not a Short on YouTube and is letterboxed on TikTok, so a short that
    # renders landscape must never reach an upload. 1080x1920 is h/w = 1.78.
    if aspect == 'vertical' and not (h > w and h / max(w, 1) >= 1.5):
        problems.append('not vertical: %dx%d (a short must be 1080x1920, got %.2f h/w)'
                        % (w, h, h / max(w, 1)))
    if aspect == 'landscape' and not (w > h):
        problems.append('not landscape: %dx%d (a full-surah video stays 16:9)' % (w, h))
    for p in problems:
        print(' -', p)
    print('OK' if not problems else 'FAIL')
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
