# Shared v2 render chain: word-by-word Amiri over a fresh real-footage background,
# rounded inset on black, Abdul Basit audio.
#
#   from render import render, verify, gate
#   render(parts_dir, out, T, fps=30, crf=22)
#   verify(out, T)      -> raises if the render is shorter than the audio
#   gate(out)           -> runs check_readability, raises if the text is unreadable
#
# make_short.py and make_part.py both call this, so the two chains cannot drift.
import json, os, subprocess, sys

from geom import CW, CH, MX, MY  # canvas size follows AYAT_ASPECT

HERE = os.path.dirname(os.path.abspath(__file__))


def filter_chain(T, fps=30, fade_out=1.0, fade_in=None):
    F = max(T - fade_out, 0.5)
    # A Short has about a second to hook, and a quarter second of fade from black spends a fifth
    # of that on nothing. Vertical gets a 0.12 s fade; the long videos keep the slower 0.25 s.
    if fade_in is None:
        fade_in = 0.12 if os.environ.get('AYAT_ASPECT', '').strip().lower() in (
            'vertical', '9:16', 'short', 'shorts', 'v') else 0.25
    return ("[1:v]format=gray[m];[0:v]format=yuv420p[f];[f][m]alphamerge[fm];"
            "color=black:s=%dx%d:r=%d[bg];"
            "[bg][fm]overlay=%d:%d:format=auto,format=yuv420p[a];"
            "[2:v]fps=%d,format=yuv420p[tx];"
            "[a][tx]blend=all_mode=lighten,fade=t=in:st=0:d=%.2f,"
            "fade=t=out:st=%.3f:d=1,format=yuv420p[v];"
            "[3:a]afade=t=in:d=0.2,afade=t=out:st=%.3f:d=0.9,"
            "loudnorm=I=-15:TP=-1.5:LRA=11[au]" % (CW, CH, fps, MX, MY, fps, fade_in, F, F))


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
    # usage: render.py PARTS OUT SECONDS [FPS]  -- test render, no clips used
    a = sys.argv
    parts, out, T = a[1], a[2], float(a[3])
    fps = int(a[4]) if len(a) > 4 else 30
    render(parts, out, T, fps=fps)
    print(summary(out, verify(out, T), None, fps))
