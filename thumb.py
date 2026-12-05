# YouTube thumbnail (1280x720) in the same v2 look: a graded still from a clip the video already
# uses, big Amiri title, ayah range under it, small brand mark. A custom thumbnail is the one part
# of a long upload that actually changes whether anyone clicks.
#
#   python3 thumb.py --clip coverr-mountain-valley-landscape-9973 \
#                    --title 'سورة الجاثية' --sub '45:1-37' \
#                    --out /downloads/ayat/surah45/thumb.jpg [--brand آيات] [--at 6]
#
# The still is taken from the clip itself, so the thumbnail matches the video. It is checked for
# legibility before it is written: a bright band behind white text means a pick-and-reshoot, not a
# silent bad thumbnail.
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
W, H = 1280, 720
FONT = f'{D}/AmiriQuran.ttf'
BAND_TOP, BAND_BOTTOM = int(H * 0.28), int(H * 0.78)
LUMA_MAX = 0.34
P95_MAX = 0.62   # one bright patch behind a glyph spoils the words even when the mean is dark

opt = {'clip': None, 'title': None, 'sub': None, 'out': None, 'brand': 'آيات', 'at': 6.0,
       'still': None}
a = sys.argv[1:]
i = 0
while i < len(a):
    k = a[i].lstrip('-')
    if k in opt and i + 1 < len(a):
        opt[k] = float(a[i + 1]) if k == 'at' else a[i + 1]
        i += 2
    else:
        print('unknown option', a[i]); raise SystemExit(2)


def die(msg):
    print('thumb: ' + msg, file=sys.stderr)
    raise SystemExit(2)


if not opt['title'] or not opt['out']:
    die('need --title and --out')
if not os.path.exists(FONT):
    die(f'missing font: {FONT}')
src = None
if opt['still']:
    # A still taken from the video itself, already graded and already 1280x720. The older uploads
    # have no local source clip, so the only footage that is truly theirs is a frame of the video.
    if not os.path.exists(opt['still']):
        die(f"no such still: {opt['still']}")
    still = opt['still']
else:
    if not opt['clip']:
        die('need --clip or --still')
    src = next((p for p in (opt['clip'], f"{D}/pool/{opt['clip']}.mp4") if os.path.exists(p)), None)
    if not src:
        die(f"no such clip: {opt['clip']}")
    still = f'{D}/thumb_still.png'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', str(opt['at']), '-i', src,
                    '-frames:v', '1', '-vf',
                    f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},'
                    'eq=brightness=-0.14:contrast=1.06:saturation=0.68,'
                    'colorbalance=bs=0.10:gs=0.04,colortemperature=6300', still], check=True)

img = Image.open(still).convert('RGB')
if img.size != (W, H):
    img = img.resize((W, H), Image.LANCZOS)

# scrim: soft dark band behind the words, same trick as the square post image
scrim = Image.new('L', (W, H), 0)
ImageDraw.Draw(scrim).rectangle([0, BAND_TOP, W, BAND_BOTTOM], fill=120)
scrim = scrim.filter(ImageFilter.GaussianBlur(90))
img = Image.composite(Image.new('RGB', (W, H), (0, 0, 0)), img, scrim).convert('RGBA')


def fit(txt, size, limit):
    f = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    bb = d.textbbox((0, 0), txt, font=f)
    if bb[2] - bb[0] <= limit:
        return f
    return ImageFont.truetype(FONT, max(24, int(size * limit / (bb[2] - bb[0]))),
                              layout_engine=ImageFont.Layout.RAQM)


def draw_glow(base, txt, cx, cy, font, alpha=255, glow=150):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bb = d.textbbox((0, 0), txt, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = cx - tw // 2 - bb[0], cy - th // 2 - bb[1]
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((x + 3, y + 4), txt, font=font, fill=(0, 0, 0, 190))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(4)))
    gl = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(gl).text((x, y), txt, font=font, fill=(255, 255, 255, glow))
    base = Image.alpha_composite(base, gl.filter(ImageFilter.GaussianBlur(9)))
    ImageDraw.Draw(base).text((x, y), txt, font=font, fill=(255, 255, 255, alpha))
    return base


cx = W // 2
img = draw_glow(img, opt['title'], cx, int(H * 0.44), fit(opt['title'], 132, W - 160))
if opt['sub']:
    img = draw_glow(img, opt['sub'], cx, int(H * 0.68), fit(opt['sub'], 54, W - 240),
                    alpha=225, glow=90)
if opt['brand']:
    img = draw_glow(img, opt['brand'], W - 96, H - 52, fit(opt['brand'], 38, 220),
                    alpha=150, glow=50)

grey = img.convert('L').crop((0, BAND_TOP, W, BAND_BOTTOM))
mean = ImageStat.Stat(grey).mean[0] / 255
hist = grey.histogram()
total = sum(hist) or 1
seen, p95 = 0, 0
for v in range(256):
    seen += hist[v]
    if seen >= total * 0.95:
        p95 = v / 255
        break
if mean > LUMA_MAX:
    die(f'text band too bright ({mean:.2f} > {LUMA_MAX}): pick a darker moment or clip')
if p95 > P95_MAX:
    die(f'bright patch behind the words (p95 {p95:.2f} > {P95_MAX}): pick a darker moment or clip')

img.convert('RGB').save(opt['out'], quality=90, optimize=True)
print(json.dumps({'out': opt['out'], 'clip': os.path.basename(src or opt['still']), 'size': [W, H],
                  'band_luma': round(mean, 3), 'band_p95': round(p95, 3),
                  'bytes': os.path.getsize(opt['out'])},
                 ensure_ascii=False))
