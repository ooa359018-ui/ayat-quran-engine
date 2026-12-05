# Chunked browser-upload copy: same maths as pack_upload.py, encoded in slices so a build that
# cannot fit one tool call still finishes. Each slice is a pure function of the master and is
# kept, so a killed run resumes. Audio is encoded once and muxed at the end, so slicing the
# video can never shift the recitation.
import os, subprocess, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pack_upload import probe, video_kbps

AUDIO_KBPS = 34
W, H = 640, 346
PRESET = 'medium'


def workdir(src):
    d = os.path.splitext(src)[0] + '_pack'
    os.makedirs(d, exist_ok=True)
    return d


def audio(src, d):
    a = f'{d}/audio.m4a'
    if os.path.exists(a) and os.path.getsize(a) > 1000:
        return a
    # Same limiter as pack_upload: 34 kbps mono overshoots the ceiling on a loud recitation.
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', src, '-vn',
                    '-af', 'alimiter=limit=0.708:level=0',
                    '-c:a', 'aac', '-b:a', f'{AUDIO_KBPS}k', '-ac', '1', a], check=True)
    return a


def chunk(src, d, i, t0, dur, kbps):
    # The bitrate is part of the name. Without it a repack at a different target reused the
    # previous target's slices and produced a file that was the old quality under the new size,
    # which is exactly the kind of silent staleness the rest of this repo guards against.
    c = f'{d}/v{i}_{kbps}k.mp4'
    if os.path.exists(c) and os.path.getsize(c) > 10000:
        return c
    tmp = c + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{t0:.3f}', '-t', f'{dur:.3f}',
                    '-i', src, '-an', '-vf', f'scale={W}:{H},fps=24',
                    '-c:v', 'libx264', '-preset', PRESET, '-b:v', f'{kbps}k',
                    '-maxrate', f'{int(kbps * 1.4)}k', '-bufsize', f'{kbps * 4}k',
                    '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, c)
    return c


def video_kbps_of(path):
    """The encoded video stream's bitrate, so a stale slice set cannot pass as the new target."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=bit_rate', '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return int((r.stdout or '').strip()) / 1000.0
    except ValueError:
        return None


def main(src, out, target_mb=8.0, nchunks=3, budget=None):
    info = probe(src)
    T = info['duration']
    kbps = video_kbps(T, target_mb, AUDIO_KBPS)
    d = workdir(src)
    print('pack_chunked: %.1f MB target -> %d kbps video for %.0f s' % (target_mb, kbps, T), flush=True)
    if kbps < 90:
        print('pack_chunked: WARNING %d kbps is under the 90 kbps floor - the %.0f MB cap cannot '
              'pay for it at this length, and the cap wins' % (kbps, target_mb), flush=True)
    a = audio(src, d)
    share = T / nchunks
    import time
    t_start = time.time()
    done = []
    for i in range(nchunks):
        t0 = i * share
        dur = min(share, T - t0)
        if budget is not None and time.time() - t_start > budget and not os.path.exists(f'{d}/v{i}_{kbps}k.mp4'):
            print(f'budget reached; chunks done: {len(done)}/{nchunks}', flush=True)
            return None
        done.append(chunk(src, d, i, t0, dur, kbps))
        print(f'chunk {i} ready ({t0:.1f}+{dur:.1f}s)', flush=True)
    lst = f'{d}/list.txt'
    open(lst, 'w').write(''.join(f"file '{c}'\n" for c in done))
    vid = f'{d}/video.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', vid], check=True)
    tmp = out + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', vid, '-i', a, '-map', '0:v:0',
                    '-map', '1:a:0', '-c', 'copy', '-movflags', '+faststart', '-shortest', tmp],
                   check=True)
    got = probe(tmp)
    probs = []
    got_kbps = video_kbps_of(tmp)
    if got_kbps is not None and got_kbps < kbps * 0.8:
        probs.append('video came out at %.0f kbps against a %.0f kbps target: the slices are '
                     'stale, delete %s and run again' % (got_kbps, kbps, d))
    if got['bytes'] > 25 * 1048576:
        probs.append('over cap')
    if (got['width'], got['height']) != (W, H):
        probs.append('shape %dx%d' % (got['width'], got['height']))
    if got['duration'] < T - 0.25:
        probs.append('%.2f s of %.2f s' % (got['duration'], T))
    if probs:
        os.remove(tmp)
        raise SystemExit('pack_chunked: refused - ' + '; '.join(probs))
    os.replace(tmp, out)
    print(json.dumps({'out': out, 'mb': round(got['bytes'] / 1048576.0, 2),
                      'seconds': round(got['duration'], 2), 'kbps': kbps,
                      'video_kbps': round(got_kbps, 0) if got_kbps else None}), flush=True)
    return out


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    b = os.environ.get('AYAT_RENDER_BUDGET')
    opt = {k: v for k, v in (x.lstrip('-').split('=', 1)
                             for x in sys.argv[1:] if x.startswith('--') and '=' in x)}
    main(a[0], a[1],
         target_mb=float(opt.get('target-mb', os.environ.get('AYAT_PACK_MB', '8'))),
         nchunks=int(os.environ.get('AYAT_PACK_CHUNKS', '4')),
         budget=float(b) if b else None)
