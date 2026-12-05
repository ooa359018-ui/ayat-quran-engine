# DEPRECATED (Dec 5 2026): this is the first-day builder from before the v2 look and before
# vertical shorts. It still works but it does not carry the current style, gates or audio chain.
# Use make_short.py for a short and fetch_surah.py + make_part.py for a long video.
import json, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

D = '/downloads/ayat'
W, H = 1024, 576
FONT = f'{D}/AmiriQuran.ttf'
SIZE = 78
SR = 16000

texts = json.load(open(f'{D}/texts.json'))
align = json.load(open(f'{D}/Abdul_Basit_Murattal_64kbps.json'))
aseg = {(r['surah'], r['ayah']): r['segments'] for r in align}

ORN = '۝'

def words_of(s, a):
    ws = texts[f'{s}:{a}'].split()
    if (s, a) == (112, 1):
        ws = ws[4:]  # basmala is in the API text but not in the audio
    return ws

def load_wav(path):
    w = wave.open(path)
    n = w.getnframes()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    return a

def build_video(name, ayahs, clips=None, group_override=None, gap=0.35, pre=0.30, tail=0.30):
    sr = SR
    pieces = [np.zeros(int(pre * sr), dtype=np.int16)]
    timeline = []
    t = pre
    for idx, (s, a) in enumerate(ayahs):
        segs = aseg[(s, a)]
        ws = words_of(s, a)
        assert len(ws) == len(segs), (s, a, len(ws), len(segs))
        st = segs[0][2] / 1000 - 0.10
        en = segs[-1][3] / 1000 + 0.25
        audio = load_wav(f'{D}/{s:03d}{a:03d}.wav')
        dur = len(audio) / sr
        st = max(st, 0.0)
        en = min(en, dur - 0.02)
        pieces.append(audio[int(st * sr):int(en * sr)])
        base = t - st
        if group_override and (s, a) in group_override:
            groups = group_override[(s, a)]
        else:
            groups = []
            i = 0
            while i < len(ws):
                j = i
                disp = segs[i][3] / 1000 - segs[i][2] / 1000
                while disp < 0.45 and j + 1 < len(ws):
                    j += 1
                    disp = segs[j][3] / 1000 - segs[i][2] / 1000
                groups.append((i, j))
                i = j + 1
        for (i, j) in groups:
            txt = ' '.join(ws[i:j + 1])
            if j == len(ws) - 1:
                txt += ' ' + ORN
            wstart = base + segs[i][2] / 1000
            if j + 1 < len(ws):
                wend = base + segs[j + 1][2] / 1000
            else:
                wend = base + segs[j][3] / 1000 + 0.12
            timeline.append((txt, wstart, wend))
        t += (en - st)
        if idx < len(ayahs) - 1:
            pieces.append(np.zeros(int(gap * sr), dtype=np.int16))
            t += gap
    pieces.append(np.zeros(int(tail * sr), dtype=np.int16))
    t += tail
    full = np.concatenate(pieces)
    with wave.open(f'{D}/{name}_audio.wav', 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(full.tobytes())
    total = len(full) / sr

    font = ImageFont.truetype(FONT, SIZE, layout_engine=ImageFont.Layout.RAQM)
    overlays = []
    for k, (txt, a0, a1) in enumerate(timeline):
        img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        bbox = d.textbbox((0, 0), txt, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (W - tw) // 2 - bbox[0]
        y = (H - th) // 2 - bbox[1]
        sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((x + 2, y + 3), txt, font=font, fill=(0, 0, 0, 160))
        sh = sh.filter(ImageFilter.GaussianBlur(3))
        gl = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(gl).text((x, y), txt, font=font, fill=(255, 255, 255, 140))
        gl = gl.filter(ImageFilter.GaussianBlur(6))
        img = Image.alpha_composite(img, sh)
        img = Image.alpha_composite(img, gl)
        ImageDraw.Draw(img).text((x, y), txt, font=font, fill=(255, 255, 255, 255))
        img.save(f'{D}/{name}_txt_{k:02d}.png')
        overlays.append((k, a0, a1))

    m = Image.new('L', (988, 534), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, 987, 533], radius=64, fill=255)
    m.save(f'{D}/{name}_mask.png')

    if clips is None:
        # fresh, never-used background (see backgrounds.py)
        from backgrounds import make_background
        bg_id = make_background(f'{D}/clip_{name}_bg.mp4', total + 1.0, name, n_clips=3, grade=False)
        print(name, 'background', bg_id)
        clips = [(f'{name}_bg', 0)]
    G = "eq=brightness=-0.05:contrast=1.06:saturation=0.72,colorbalance=bs=0.10:gs=0.04,colortemperature=6300"
    per = total / len(clips)
    inputs = []
    for c, _ in clips:
        inputs += ['-i', f'{D}/clip_{c}.mp4']
    inputs += ['-loop', '1', '-t', f'{total:.3f}', '-i', f'{D}/{name}_mask.png']
    for k, _, _ in overlays:
        inputs += ['-loop', '1', '-t', f'{total:.3f}', '-i', f'{D}/{name}_txt_{k:02d}.png']
    inputs += ['-i', f'{D}/{name}_audio.wav']
    nc = len(clips)
    fc = []
    for ci, (c, st0) in enumerate(clips):
        fc.append(f"[{ci}:v]trim={st0}:{st0 + per + 0.2},setpts=PTS-STARTPTS,fps=30,scale=988:534:force_original_aspect_ratio=increase,crop=988:534,{G}[c{ci}]")
    fc.append("".join(f"[c{i}]" for i in range(nc)) + f"concat=n={nc}:v=1:a=0,format=yuv420p[foot]")
    fc.append(f"[{nc}:v]format=gray[imask]")
    fc.append("[foot][imask]alphamerge[footm]")
    fc.append(f"color=black:s=1024x576:r=30:d={total:.3f}[bg]")
    fc.append("[bg][footm]overlay=18:21:format=auto[v0]")
    last = 'v0'
    for k, a0, a1 in overlays:
        idx = nc + 1 + k
        fc.append(f"[{last}][{idx}:v]overlay=0:0:enable='between(t,{a0:.3f},{a1:.3f})'[v{k + 1}]")
        last = f'v{k + 1}'
    fc.append(f"[{last}]fade=t=in:st=0:d=0.3,fade=t=out:st={total - 0.7:.3f}:d=0.7,format=yuv420p[vout]")
    ai = nc + 1 + len(overlays)
    fc.append(f"[{ai}:a]afade=t=in:st=0:d=0.15,afade=t=out:st={total - 0.85:.3f}:d=0.8,loudnorm=I=-15:TP=-1.5:LRA=11[aout]")
    cmd = (['ffmpeg', '-y', '-v', 'error'] + inputs +
           ['-filter_complex', ';'.join(fc), '-map', '[vout]', '-map', '[aout]',
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart',
            '-t', f'{total:.3f}', f'{D}/{name}.mp4'])
    subprocess.run(cmd, check=True)
    print(name, 'total', round(total, 2), 'screens', len(overlays))
    for txt, a0, a1 in timeline:
        print(f'  {a0:6.2f}-{a1:6.2f}  {txt}')

if __name__ == '__main__':
    build_video('short1_sharh', [(94, 5), (94, 6), (94, 7), (94, 8)],
                [('coverr-man-walking-through-the-forest-9049', 4),
                 ('coverr-tree-in-the-mist-4598', 6),
                 ('coverr-foggy-mountains-in-fanal-madeira-island-5183', 5)])
    build_video('short2_ikhlas', [(112, 1), (112, 2), (112, 3), (112, 4)],
                [('coverr-woods-covered-by-fog-8066', 3),
                 ('coverr-forest-covered-by-a-thick-fog-3180', 4),
                 ('coverr-man-walking-through-the-forest-9049', 12)],
                group_override={(112, 3): [(0, 1), (2, 3)]})
    print('DONE')
