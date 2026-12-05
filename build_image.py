# Ayah image (1080x1080) in the v2 look: a graded still inside a rounded inset on black,
# word-by-word Amiri text over it, with a soft dark scrim so white Arabic stays readable.
#
#   python build_image.py --clip coverr-a-mosque-at-night-8927 --surah 55 --ayah 1 \
#                         --out /downloads/ayat/post_55_1.jpg [--caption 'الرحمن ١'] [--brand آيات]
#
# The first version hardcoded a clip that no longer exists and a texts.json that was never in
# the repo, so it could not run. Text now comes from the pipeline's own surah<S>/t.json, the
# clip is resolved inside pool/, and the result is checked for legibility before it is written.
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
S = 1080
MARGIN = 26
INNER = S - 2 * MARGIN
RADIUS = 70
FONT = f'{D}/AmiriQuran.ttf'
SCRIM_MAX = 0.50  # mean luma above this inside the text band means the text may be unreadable

opt = {'clip': 'coverr-a-mosque-at-night-8927', 'surah': None, 'ayah': None,
       'out': f'{D}/post_image.jpg', 'caption': None, 'brand': 'آيات', 'text': None}
a = sys.argv[1:]
i = 0
while i < len(a):
    k = a[i].lstrip('-')
    if k in opt and i + 1 < len(a):
        v = a[i + 1]
        opt[k] = int(v) if k in ('surah', 'ayah') else v
        i += 2
    else:
        print('unknown option', a[i]); raise SystemExit(2)


def die(msg):
    print('build_image: ' + msg, file=sys.stderr)
    raise SystemExit(2)


def resolve_clip(c):
    for p in (c, f'{D}/pool/{c}.mp4', f'{D}/clip_{c}.mp4'):
        if os.path.exists(p):
            return p
    die(f'no such clip: {c} (looked in {D}/pool/)')


src = resolve_clip(opt['clip'])
if not os.path.exists(FONT):
    die(f'missing font: {FONT}')

text = opt['text']
if text is None:
    if opt['surah'] is None or opt['ayah'] is None:
        die('give --text, or --surah and --ayah')
    tp = f'{D}/surah{opt["surah"]}/t.json'
    if not os.path.exists(tp):
        die(f'missing {tp}')
    tj = json.load(open(tp))
    text = tj.get(str(opt['ayah']))
    if not text:
        die(f'no text for ayah {opt["ayah"]} in {tp}')

# 1. graded dark still inside the rounded inset
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', '8', '-i', src,
                '-frames:v', '1', '-vf',
                f"scale={INNER}:{INNER}:force_original_aspect_ratio=increase,crop={INNER}:{INNER},"
                "eq=brightness=-0.12:contrast=1.05:saturation=0.65,"
                "colorbalance=bs=0.10:gs=0.04,colortemperature=6300",
                f'{D}/img_still.png'], check=True)

still = Image.open(f'{D}/img_still.png').convert('RGB')
mask = Image.new('L', (INNER, INNER), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, INNER - 1, INNER - 1], radius=RADIUS, fill=255)

# 2. scrim: soft dark band behind the text so a bright sky cannot wash the words out
band_top, band_bottom = int(INNER * 0.30), int(INNER * 0.80)
scrim = Image.new('L', (INNER, INNER), 0)
ImageDraw.Draw(scrim).rectangle([0, band_top, INNER, band_bottom], fill=110)
scrim = scrim.filter(ImageFilter.GaussianBlur(80))
dark = Image.new('RGB', (INNER, INNER), (0, 0, 0))
still = Image.composite(dark, still, scrim)

canvas = Image.new('RGB', (S, S), (0, 0, 0))
canvas.paste(still, (MARGIN, MARGIN), mask)
img = canvas.convert('RGBA')

# 3. text, two lines
tail = text.split('ۗ')[-1].strip()
words = tail.split()
if opt['ayah'] == 1 and len(words) > 4:
    words = words[4:]          # drop the basmala the Uthmani text carries on ayah 1
if not words:
    die('the chosen text has no words after the waqf mark')
if len(words) <= 4:            # short ayah: one centred line beats a stub second line
    line1, line2 = ' '.join(words) + ' ۝', None
else:
    line1, line2 = ' '.join(words[:3]), ' '.join(words[3:]) + ' ۝'
caption = opt['caption'] or ''

f_big = ImageFont.truetype(FONT, 92, layout_engine=ImageFont.Layout.RAQM)
f_ref = ImageFont.truetype(FONT, 40, layout_engine=ImageFont.Layout.RAQM)
f_mark = ImageFont.truetype(FONT, 34, layout_engine=ImageFont.Layout.RAQM)


def fit(txt, font, limit=INNER - 60):
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    bb = d.textbbox((0, 0), txt, font=font)
    if bb[2] - bb[0] <= limit:
        return font
    size = max(28, int(font.size * limit / (bb[2] - bb[0])))
    return ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)


def draw_glow(base, txt, cx, cy, font, alpha_main=255, glow=140):
    layer = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bbox = d.textbbox((0, 0), txt, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = cx - tw // 2 - bbox[0]
    y = cy - th // 2 - bbox[1]
    sh = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((x + 2, y + 3), txt, font=font, fill=(0, 0, 0, 170))
    sh = sh.filter(ImageFilter.GaussianBlur(3))
    gl = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gl).text((x, y), txt, font=font, fill=(255, 255, 255, glow))
    gl = gl.filter(ImageFilter.GaussianBlur(7))
    base = Image.alpha_composite(base, sh)
    base = Image.alpha_composite(base, gl)
    ImageDraw.Draw(base).text((x, y), txt, font=font, fill=(255, 255, 255, alpha_main))
    return base


cx, cy = S // 2, S // 2 - 30


def text_h(txt, font):
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    bb = d.textbbox((0, 0), txt, font=font)
    return bb[3] - bb[1]


if line2 is None:
    f1 = fit(line1, f_big)
    img = draw_glow(img, line1, cx, cy, f1)
    bottom = cy + text_h(line1, f1) // 2
else:
    f1, f2 = fit(line1, f_big), fit(line2, f_big)
    img = draw_glow(img, line1, cx, cy - 70, f1)
    img = draw_glow(img, line2, cx, cy + 70, f2)
    bottom = cy + 70 + text_h(line2, f2) // 2
if caption:
    # placed from the measured bottom of the text, never at a fixed offset that can collide
    img = draw_glow(img, caption, cx, bottom + 90, fit(caption, f_ref), alpha_main=190, glow=80)
if opt['brand']:
    img = draw_glow(img, opt['brand'], cx, S - MARGIN - 55, fit(opt['brand'], f_mark),
                    alpha_main=120, glow=50)

# 4. legibility check on the text band, then write
grey = img.convert('L').crop((MARGIN, MARGIN + band_top, S - MARGIN, MARGIN + band_bottom))
mean = ImageStat.Stat(grey).mean[0] / 255
if mean > SCRIM_MAX:
    die(f'text band is too bright ({mean:.2f} > {SCRIM_MAX}): raise the scrim or pick a darker clip')
img.convert('RGB').save(opt['out'], quality=92)
print(json.dumps({'out': opt['out'], 'clip': os.path.basename(src), 'text_band_luma': round(mean, 3),
                  'readable': True}, ensure_ascii=False))
print('IMAGE_DONE')
