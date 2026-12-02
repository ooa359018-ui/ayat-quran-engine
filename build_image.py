import json, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

D = '/downloads/ayat'
S = 1080
MARGIN = 26
INNER = S - 2 * MARGIN
RADIUS = 70

# 1. graded dark still from the tree-in-the-mist clip
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', '8',
                '-i', f'{D}/clip_coverr-tree-in-the-mist-4598.mp4',
                '-frames:v', '1', '-vf',
                f"scale={INNER}:{INNER}:force_original_aspect_ratio=increase,crop={INNER}:{INNER},"
                "eq=brightness=-0.12:contrast=1.05:saturation=0.65,colorbalance=bs=0.10:gs=0.04,colortemperature=6300",
                f'{D}/img_still.png'], check=True)

still = Image.open(f'{D}/img_still.png').convert('RGB')
mask = Image.new('L', (INNER, INNER), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, INNER - 1, INNER - 1], radius=RADIUS, fill=255)
canvas = Image.new('RGB', (S, S), (0, 0, 0))
canvas.paste(still, (MARGIN, MARGIN), mask)
img = canvas.convert('RGBA')

# 2. text
texts = json.load(open(f'{D}/texts.json'))
tail = texts['13:28'].split('ۗ')[-1].strip()
words = tail.split()
line1 = ' '.join(words[:3])
line2 = ' '.join(words[3:]) + ' ۝'

FONT = f'{D}/AmiriQuran.ttf'
f_big = ImageFont.truetype(FONT, 92, layout_engine=ImageFont.Layout.RAQM)
f_ref = ImageFont.truetype(FONT, 40, layout_engine=ImageFont.Layout.RAQM)
f_mark = ImageFont.truetype(FONT, 34, layout_engine=ImageFont.Layout.RAQM)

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

cx = S // 2
cy = S // 2 - 30
img = draw_glow(img, line1, cx, cy - 70, f_big)
img = draw_glow(img, line2, cx, cy + 70, f_big)
img = draw_glow(img, 'الرعد ٢٨', cx, cy + 230, f_ref, alpha_main=190, glow=80)
img = draw_glow(img, 'آيات', cx, S - MARGIN - 55, f_mark, alpha_main=120, glow=50)

img.convert('RGB').save(f'{D}/post_image_raad.jpg', quality=92)
print('IMAGE_DONE')
