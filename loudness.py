# Integrated loudness of a finished render, so the channel sounds the same from one video to the
# next. A recitation that jumps 6 dB between the 5 AM short and the noon long is the kind of thing
# nobody notices on the timeline and everybody notices with headphones.
#   python3 loudness.py FILE [FILE ...] [--target -16]
# Prints one line per file and exits 1 when a file is more than TOLERANCE off the target.
import re, subprocess, sys

TARGET = -15.0     # LUFS: the loudnorm target the build already renders to (see README)
TOLERANCE = 2.0    # dB either way before it is worth touching the render


def measure(path):
    """Integrated loudness (LUFS) and true peak (dBTP) from ffmpeg's ebur128 summary."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path,
                        '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True)
    text = r.stderr or ''
    i = re.findall(r'I:\s*(-?\d+\.\d+)\s*LUFS', text)
    p = re.findall(r'Peak:\s*(-?\d+\.\d+)\s*dBFS', text)
    if not i:
        return None, None
    return float(i[-1]), (float(p[-1]) if p else None)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    target = TARGET
    for a in argv[1:]:
        if a.startswith('--target'):
            target = float(a.split('=', 1)[1]) if '=' in a else target
    bad = 0
    for f in args:
        lufs, peak = measure(f)
        if lufs is None:
            print('%-60s  unreadable' % f)
            bad += 1
            continue
        off = lufs - target
        flag = 'ok' if abs(off) <= TOLERANCE else ('LOUD' if off > 0 else 'QUIET')
        print('%-60s  %6.1f LUFS  %5.1f dBTP  %+5.1f from target  %s'
              % (f, lufs, peak if peak is not None else 0.0, off, flag))
        if flag != 'ok':
            bad += 1
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
