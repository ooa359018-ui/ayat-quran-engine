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
import json, os, re, subprocess, sys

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

# Audio is half of a recitation video, and until now nothing measured it. A file that is 12 dB
# quieter than the last one plays as a whisper on a phone; a file that opens with a second of
# silence loses the hook before the first word. Both are measured here on a sample so the check
# stays fast on a 36-minute surah.
QUIET_LUFS = -24.0   # below this the recitation is too quiet next to normal YouTube audio
LOUD_LUFS = -10.0    # above this it clips on phone speakers
MAX_LEAD_SILENCE = 1.2


def measure_audio(f, sample=60):
    out = {'lufs': None, 'lead_silence': None}
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-t', str(sample), '-i', f,
                        '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True)
    txt = r.stderr
    try:
        js = txt[txt.rindex('{'):txt.rindex('}') + 1]
        out['lufs'] = round(float(json.loads(js)['input_i']), 1)
    except Exception:
        pass
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-t', '6', '-i', f,
                        '-af', 'silencedetect=noise=-45dB:d=0.25', '-f', 'null', '-'],
                       capture_output=True, text=True)
    m = re.search(r'silence_start: (\d+\.?\d*)', r.stderr)
    if m and float(m.group(1)) <= 0.05:
        e = re.search(r'silence_end: (\d+\.?\d*)', r.stderr)
        out['lead_silence'] = round(float(e.group(1)) if e else 6.0, 2)
    elif m is None:
        out['lead_silence'] = 0.0
    return out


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
    audio = measure_audio(f) if 'audio' in kinds else {}
    if audio:
        print('audio: %s LUFS, leading silence %ss'
              % (audio.get('lufs'), audio.get('lead_silence')))
        if audio.get('lufs') is not None and audio['lufs'] < QUIET_LUFS:
            print(' - audio is very quiet: %.1f LUFS (want above %.0f)' % (audio['lufs'], QUIET_LUFS))
        if audio.get('lufs') is not None and audio['lufs'] > LOUD_LUFS:
            print(' - audio is very loud: %.1f LUFS (want below %.0f)' % (audio['lufs'], LOUD_LUFS))
        if (audio.get('lead_silence') or 0) > MAX_LEAD_SILENCE:
            print(' WARN leading silence %ss: the first word arrives late'
                  % audio['lead_silence'])
    for p in problems:
        print(' -', p)
    print('OK' if not problems else 'FAIL')
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
