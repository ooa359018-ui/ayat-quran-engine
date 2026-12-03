# Fresh-background picker for the ayat engine.
# Rule (user, Dec 4): every video gets a background no earlier video has used.
#
#   from backgrounds import make_background
#   bg_id = make_background('/path/out.mp4', duration_s, 'video-name')
#
# A background id looks like
#   proc:<palette>:<seed>   a generated, slowly moving gradient scene (unlimited supply:
#                           16 palettes x any seed, so ids never run out)
# Used ids are kept in backgrounds_used.json next to this file. A new video
# always takes the first id that is not in that file, then records it.
import json, os, subprocess, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
REG = os.path.join(HERE, 'backgrounds_used.json')
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
W, H = 988, 534

# name: (c0, c1, c2) dark, muted palettes so white calligraphy stays readable
PALETTES = {
    'dawn':     ('0x1b1330', '0x7a3b4f', '0x0a0a14'),
    'ocean':    ('0x06202e', '0x1b6e86', '0x030b12'),
    'emerald':  ('0x071f19', '0x1d6b52', '0x030b09'),
    'dusk':     ('0x1a1026', '0x4b3b7a', '0x07060d'),
    'desert':   ('0x2a1a0c', '0x8a5a2b', '0x0c0804'),
    'night':    ('0x050914', '0x1c2f5c', '0x020308'),
    'rose':     ('0x2a0f1c', '0x8c3a5e', '0x0b0509'),
    'teal':     ('0x04201f', '0x2a8a82', '0x020a0a'),
    'amber':    ('0x2b1a05', '0xa8741a', '0x0c0702'),
    'plum':     ('0x1c0b24', '0x6a2f86', '0x08030b'),
    'forest':   ('0x0c1d0a', '0x4a7a2c', '0x040a03'),
    'steel':    ('0x0e1722', '0x4b6a85', '0x05080c'),
    'sunrise':  ('0x2a1410', '0xc2603a', '0x0d0605'),
    'lagoon':   ('0x062a30', '0x2fa39a', '0x02100f'),
    'twilight': ('0x120d2a', '0x3a5aa8', '0x05040c'),
    'olive':    ('0x1a1c08', '0x6f7a2a', '0x080903'),
}


def _load():
    if os.path.exists(REG):
        return json.load(open(REG))
    return {'used': []}


def _candidates():
    """Deterministic, endless order: every palette with seed 1, then seed 2, ..."""
    names = list(PALETTES)
    seed = 1
    while True:
        for n in names:
            yield f'proc:{n}:{seed}'
        seed += 1


def pick(video_name):
    reg = _load()
    used = {u['id'] for u in reg['used']}
    for cid in _candidates():
        if cid not in used:
            reg['used'].append({'id': cid, 'video': video_name,
                                'date': datetime.date.today().isoformat()})
            json.dump(reg, open(REG, 'w'), indent=1, ensure_ascii=False)
            return cid


def _render(cid, out, dur):
    kind, a, b = cid.split(':')[0], cid.split(':')[1], cid.split(':')[2]
    if kind == 'proc':
        c0, c1, c2 = PALETTES[a]
        seed = int(b)
        # second, faster layer drifts over the first for slow light movement
        base = (f"gradients=s={W}x{H}:r=30:d={dur:.2f}:c0={c0}:c1={c1}:c2={c2}"
                f":nb_colors=3:seed={seed}:speed=0.006:type={seed % 4}")
        light = (f"gradients=s={W}x{H}:r=30:d={dur:.2f}:c0={c1}:c1=0x000000:c2={c1}"
                 f":nb_colors=3:seed={seed * 7 + 3}:speed=0.015:type=1")
        fc = (f"[0:v]gblur=sigma=30[b];[1:v]gblur=sigma=70,eq=brightness=-0.25[l];"
              f"[b][l]blend=all_mode=screen:all_opacity=0.35,"
              f"vignette=angle=0.6,noise=alls=6:allf=t,format=yuv420p[v]")
        cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', base,
               '-f', 'lavfi', '-i', light, '-filter_complex', fc, '-map', '[v]',
               '-t', f'{dur:.2f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', out]
    else:
        raise ValueError(cid)
    subprocess.run(cmd, check=True)


def make_background(out, duration, video_name):
    """Pick an unused background, render it to `out`, return its id."""
    cid = pick(video_name)
    _render(cid, out, duration)
    return cid


if __name__ == '__main__':
    import sys
    print(make_background(sys.argv[1], float(sys.argv[2]), sys.argv[3]))
