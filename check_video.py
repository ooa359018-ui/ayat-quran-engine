# Pre-upload check: duration, size and stream sanity per platform.
#   python3 check_video.py FILE.mp4 [--platform youtube|tiktok|x|threads|pinterest] [--max-min N] [--max-mb N]
#                                     [--aspect vertical|landscape|any] [--strict-audio]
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
# Two tiers, because they answer different questions. The band is the channel's own sound: every
# render measured so far sits at -16.1, -15.5 and -15.2 LUFS, so -20/-12 catches a render that
# drifted without dropping a slot over taste. The broken limits are the ones where the file is
# not a recitation any more - near silent, or hot enough to clip - and those fail the check.
QUIET_LUFS = -20.0   # below this the recitation is quiet next to the rest of the channel
LOUD_LUFS = -12.0    # above this it is louder than the channel has ever shipped
BROKEN_QUIET_LUFS = -30.0   # effectively silent on a phone
BROKEN_LOUD_LUFS = -6.0     # clipping
MAX_TRUE_PEAK = -1.0        # dBTP: above this the encode is riding the ceiling
BROKEN_TRUE_PEAK = 1.0      # dBTP: a lossy copy of an unclipped master can overshoot a little,
                            # but past a full dB it is audible on a phone speaker
MAX_LEAD_SILENCE = 1.2


def measure_audio(f, sample=60):
    out = {'lufs': None, 'true_peak': None, 'lead_silence': None}
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-t', str(sample), '-i', f,
                        '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True)
    txt = r.stderr
    try:
        js = txt[txt.rindex('{'):txt.rindex('}') + 1]
        d = json.loads(js)
        out['lufs'] = round(float(d['input_i']), 1)
        out['true_peak'] = round(float(d['input_tp']), 1)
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


LOUDNESS_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'loudness_log.jsonl')


def log_audio(f, dur, audio):
    """One row per measured render, so the digest can quote the number and show it move.

    Appended by the check itself rather than by whoever uploads, because a step that depends on
    somebody remembering to pass a flag is the same failure this file exists to catch.
    """
    if audio.get('lufs') is None:
        return
    try:
        import datetime, math, tempfile
        # A selftest's synthetic silent audio measures -inf and lives in a temp dir. Logging it put
        # rows of "-inf LUFS" in the file the digest quotes loudness from, which reads as a broken
        # render rather than as a test fixture.
        if not math.isfinite(float(audio.get('lufs'))):
            return
        if os.path.realpath(f).startswith(os.path.realpath(tempfile.gettempdir()) + os.sep):
            return
        row = {'file': os.path.abspath(f), 'dur': round(float(dur or 0), 1),
               'lufs': audio.get('lufs'), 'true_peak': audio.get('true_peak'),
               'ts': datetime.datetime.now().astimezone().isoformat(timespec='seconds')}
        with open(LOUDNESS_LOG, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    except Exception:
        pass


def audio_notes(audio, strict=False):
    """(warnings, problems) for one render's audio.

    Split out of main() so selftest can drive it with numbers instead of an ffmpeg run, and so
    there is exactly one place that decides what a quiet render means. A warning is printed and
    the upload still goes; a problem fails the check, because a file that is silent or clipping
    is not a worse video, it is not a video.
    """
    warns, probs, peak_warns = [], [], []
    lufs = audio.get('lufs')
    if lufs is not None:
        if lufs < BROKEN_QUIET_LUFS:
            probs.append('audio is effectively silent: %.1f LUFS (below %.0f)'
                         % (lufs, BROKEN_QUIET_LUFS))
        elif lufs < QUIET_LUFS:
            warns.append('audio is quiet: %.1f LUFS (channel sits near -15, want above %.0f)'
                         % (lufs, QUIET_LUFS))
        if lufs > BROKEN_LOUD_LUFS:
            probs.append('audio is clipping: %.1f LUFS (above %.0f)' % (lufs, BROKEN_LOUD_LUFS))
        elif lufs > LOUD_LUFS:
            warns.append('audio is loud: %.1f LUFS (channel sits near -15, want below %.0f)'
                         % (lufs, LOUD_LUFS))
    # The true peak is a warning even under strict. A 34 kbps mono AAC of a full-scale recitation
    # overshoots by a few tenths whatever the source, and that is not audible; blocking an evening
    # over it would trade a real slot for a measurement. Only a genuinely squared waveform fails.
    tp = audio.get('true_peak')
    if tp is not None and tp > BROKEN_TRUE_PEAK:
        probs.append('true peak %.1f dBTP: the waveform is squared off' % tp)
    elif tp is not None and tp > MAX_TRUE_PEAK:
        peak_warns.append('true peak %.1f dBTP: the encode is riding the ceiling (want below %.0f)'
                          % (tp, MAX_TRUE_PEAK))
    if (audio.get('lead_silence') or 0) > MAX_LEAD_SILENCE:
        warns.append('leading silence %ss: the first word arrives late' % audio['lead_silence'])
    if strict:
        # The evening board passes --strict-audio: hours of runway left, so a render that drifted
        # off the channel's loudness is worth fixing rather than shipping. The morning build and
        # the slot preflight leave it off, because a missed slot is worse than a quiet one.
        probs.extend(warns)
        warns = []
    return warns + peak_warns, probs


def main(argv):
    args, plat, max_min, max_mb, aspect, strict = [], 'youtube', None, None, 'any', False
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == '--strict-audio':
            strict = True; i += 1; continue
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
    mb = os.path.getsize(f) / 1e6   # decimal MB, like the board and pack_upload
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
        print('audio: %s LUFS, true peak %s dBTP, leading silence %ss'
              % (audio.get('lufs'), audio.get('true_peak'), audio.get('lead_silence')))
        if audio.get('lufs') is None:
            # A check that could not read the loudness must not read as a pass: that is how a
            # guard quietly stops guarding.
            problems.append('audio loudness could not be measured, so the audio is unchecked')
        warns, probs = audio_notes(audio, strict)
        for w in warns:
            print(' WARN', w)
        problems.extend(probs)
        log_audio(f, dur, audio)
    for p in problems:
        print(' -', p)
    print('OK' if not problems else 'FAIL')
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
