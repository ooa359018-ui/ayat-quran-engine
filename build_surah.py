# Full-surah builder (v2 style): python build_surah.py SURAH NUM_AYAHS [GAP_SECONDS [FIRST_AYAH LAST_AYAH PART_TAG]]
# Work dir <AYAT_DIR>/surah<S> needs NNN.wav (everyayah, 16k mono) and t.json.
# Fails fast with a readable message when text, audio or segment timing is missing, instead of
# dying halfway through a render. Honors AYAT_DIR like the rest of the pipeline.
import json, os, sys, unicodedata, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

S = int(sys.argv[1]); N = int(sys.argv[2])
# The format forbids inserted silence between ayahs (owner, Dec 8 2026): the recitation runs from
# one ayah straight into the next, with no pause, no break card and no transition beat. The
# positional GAP argument is still accepted so every older call site keeps working, and it is
# deliberately ignored - a build cannot ask for a gap any more. FORMAT.md records the rule.
_GAP_ARG = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
GAP = 0.0
# The splice between two ayahs is the reciter's own boundary, not a manufactured beat: the last
# word keeps 0.10 s of its tail and the next ayah starts 0.10 s before its first word, so the
# two sit 0.20 s apart. The old 0.25 s tail plus 0.30 s of inserted silence is what put an
# audible beat between ayahs; cutting to the word and adding silence back is the same mistake
# wearing a smaller number.
HEAD = 0.10
TAIL = 0.10
if _GAP_ARG:
    print('build_surah: a gap of %.2f s was asked for and ignored - the format has no gaps '
          'between ayahs' % _GAP_ARG, flush=True)
A0 = int(sys.argv[4]) if len(sys.argv) > 4 else 1
# A chapter build opens with the basmala; a fragment build (a short, a part cut from another
# reciter's per-ayah files) has no basmala slice to open with and says so out loud.
NO_BASMALA = '--no-basmala' in sys.argv
A1 = int(sys.argv[5]) if len(sys.argv) > 5 else N
TAG = sys.argv[6] if len(sys.argv) > 6 else ''
# The one prep every build goes through, so the excluded-ayah guard sits here as well as in the
# two builders: a direct call is refused before the tag folder is even made.
import excluded; excluded.guard(S, A0, A1, kind='full')
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
M = f'{D}/surah{S}'; PM = f'{M}/{TAG}'
os.makedirs(PM, exist_ok=True)
from geom import CW as W, CH as H, RADIUS, FONT_SIZE, TEXT_CY  # 16:9 or 9:16 via AYAT_ASPECT
from geom import W as MW, H as MH  # the footage inset: mask must match the background video
SR = int(os.environ.get('AYAT_SR', '44100'))  # must match the wav files (fetch_surah writes 44.1k)
FONT = f'{D}/AmiriQuran.ttf'
# Optional standing surah label at the top of every frame (AYAT_LABEL='سورة الفجر').
# Off by default: the look is the approved v2 style, so this stays opt-in until the owner says yes.
LABEL = os.environ.get('AYAT_LABEL', '').strip()
ORN = '\u06dd'          # ARABIC END OF AYAH: Amiri draws the digits that follow it inside the ring
ARABIC_DIGITS = '\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669'


def arabic_number(n):
    """The ayah number as Arabic-Indic digits, which is what U+06DD is shaped to enclose."""
    return ''.join(ARABIC_DIGITS[int(c)] for c in str(n))


def die(msg):
    print('build_surah: ' + msg, file=sys.stderr)
    raise SystemExit(2)


# The word timings are a property of the RECITATION, not of the text: each word's millisecond
# span comes from a segments file recorded against one reciter's audio. Laying one reciter's
# timings over another reciter's voice drifts inside the first ayah, because the words are placed
# by clock, not by listening. So the audio source and its segment file are named together, and a
# non-Abdul-Basit source must bring its own rather than inherit his by default.
AUDIO_DIR = os.environ.get('AYAT_AUDIO_DIR', 'Abdul_Basit_Murattal_192kbps')
ALIGN = os.environ.get('AYAT_ALIGN', f'{D}/Abdul_Basit_Murattal_64kbps.json')
if 'abdul_basit' not in AUDIO_DIR.lower() and not os.environ.get('AYAT_ALIGN'):
    die('audio source %s is not Abdul Basit, so its word timings cannot come from his segment '
        'file: set AYAT_ALIGN to the segments JSON recorded against %s' % (AUDIO_DIR, AUDIO_DIR))

for p, what in ((f'{M}/t.json', 'surah text'), (ALIGN, 'everyayah segment index'),
                (FONT, 'AmiriQuran.ttf font')):
    if not os.path.exists(p):
        die(f'missing {what}: {p}')
t = json.load(open(f'{M}/t.json'))
al = json.load(open(ALIGN))
seg = {r['ayah']: r['segments'] for r in al if r['surah'] == S}
rng = range(A0, A1 + 1)
miss_t = [a for a in rng if str(a) not in t]
miss_a = [a for a in rng if not os.path.exists(f'{M}/{a:03d}.wav')]
miss_s = [a for a in rng if a not in seg]
if miss_t:
    die(f'no text for ayahs {miss_t} in {M}/t.json')
if miss_a:
    die(f'missing audio for ayahs {miss_a} ({M}/NNN.wav)')
if miss_s:
    die(f'no segment timing for ayahs {miss_s}')


BASMALA = ('بسم', 'الله', 'الرحمن', 'الرحيم')


def bare(w):
    """Letters only, no diacritics, so the basmala matches however it is written."""
    w = ''.join(c for c in w if unicodedata.category(c) == 'Lo')
    w = w.replace('ٱ', 'ا').replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return w.replace('ى', 'ي').replace('ة', 'ه')


def tokenize(a):
    ws = []
    for w in t[str(a)].split():
        if any(unicodedata.category(c) == 'Lo' for c in w):
            ws.append(w)
        elif ws:
            # No space: with one, Amiri draws a waqf mark as its own glyph at the end of the line
            # and a lone ornament floats above the text. Joined to the word it belongs to, it sits
            # where a reader expects it.
            ws[-1] += w
    return ws


def words(a):
    ws = tokenize(a)
    if a == 1:
        # Strip the basmala only when ayah 1 actually opens with it. It used to be stripped
        # unconditionally, so a chapter text that does not carry it (a Tanzil file) silently lost
        # its first four words and the render still looked fine, just short.
        head = tuple(bare(w) for w in ws[:4])
        if head == BASMALA:
            # Al-Fatiha's ayah 1 IS the basmala, so stripping it would leave the ayah with no
            # words at all. Strip only when something follows the four basmala words.
            if len(ws) > 4:
                ws = ws[4:]
        elif head and head[0].startswith('بسم'):
            die('ayah 1 starts with a basmala that is not the four words this strips: %r' % (ws[:4],))
    return ws


# A short only has a couple of seconds to hook, so the first word is on screen almost at
# once: a 0.15 s lead instead of 0.4 s of black.
LEAD = float(os.environ.get('AYAT_LEAD', '0.15'))
pieces = [np.zeros(int(LEAD * SR), dtype=np.int16)]
tl = []
T = LEAD
# The basmala is its own entry when the timings and the cut carry it. The reciter says it before
# ayah 1, and a chapter that starts at tabaraka has dropped six and a half seconds of the
# recitation. One screen of its four words, and no ayah number: it is not an ayah.
# A build that opens the chapter cannot open it without the basmala: the reciter says it, so
# shipping a chapter that starts at the first ayah drops six and a half seconds of the recitation
# and looks like a normal video while doing it. Missing slice or missing words is a refusal, not a
# silent skip. --allow-no-basmala is for a deliberate fragment (--ayahs 3-4), never for a chapter.
have_bas = A0 == 1 and not NO_BASMALA
if have_bas:
    if 0 not in seg:
        die('no basmala span in %s: cut it with aaqib_prepare --with-basmala' % ALIGN)
    if not os.path.exists(f'{M}/000.wav'):
        die('no 000.wav in %s: the basmala slice is missing' % M)
    _raw = tokenize(1)
    if len(_raw) < 4 or tuple(bare(w) for w in _raw[:4]) != BASMALA:
        die('ayah 1 does not open with the four basmala words: %r' % (_raw[:4],))
    BASMALA_WORDS = _raw[:4]
else:
    BASMALA_WORDS = []
entries = ([0] if have_bas else []) + list(rng)

for a in entries:
    sg = seg[a]
    ws = BASMALA_WORDS if a == 0 else words(a)
    if not ws:
        die(f'ayah {a} produced no words')
    if len(ws) != len(sg):  # alignment mismatch: spread words over the ayah span by length
        a0 = sg[0][2]; a1 = sg[-1][3]; tot = sum(len(w) for w in ws); acc = 0; sg = []
        for i, w in enumerate(ws):
            s0 = a0 + (a1 - a0) * acc / tot; acc += len(w)
            sg.append([i, i + 1, int(s0), int(a0 + (a1 - a0) * acc / tot)])
    wv = wave.open(f'{M}/{a:03d}.wav')
    if wv.getframerate() != SR:
        die(f'ayah {a}: {M}/{a:03d}.wav is {wv.getframerate()} Hz but AYAT_SR={SR}; '
            're-convert it (make_short.py does this automatically)')
    au = np.frombuffer(wv.readframes(wv.getnframes()), dtype=np.int16).copy()
    dur = len(au) / SR
    st = max(sg[0][2] / 1000 - HEAD, 0)
    en = min(sg[-1][3] / 1000 + TAIL, dur - .02)
    if en <= st:
        die(f'ayah {a}: audio span is empty (st={st:.2f} en={en:.2f} dur={dur:.2f})')
    pieces.append(au[int(st * SR):int(en * SR)])
    base = T - st
    i = 0
    while i < len(ws):
        j = i
        while sg[j][3] / 1000 - sg[i][2] / 1000 < .45 and j + 1 < len(ws) and len((' '.join(ws[i:j + 2]))) < 34:
            j += 1
        txt = ' '.join(ws[i:j + 1])
        if j == len(ws) - 1 and a != 0:
            # The number goes inside the ring: U+06DD on its own draws an empty ornament, which
            # reads as a hole where the ayah number belongs. The basmala gets no ring at all.
            txt += ' ' + ORN + arabic_number(a)
        a0 = base + sg[i][2] / 1000
        a1 = base + sg[j + 1][2] / 1000 if j + 1 < len(ws) else base + sg[j][3] / 1000 + .12
        tl.append((txt, a0, a1)); i = j + 1
    T += en - st
    # No silence is ever inserted between ayahs (FORMAT.md): the loop goes straight on to the next
    # ayah's audio. GAP is pinned to 0 above, so the padding that used to live here cannot return.
pieces.append(np.zeros(int(.4 * SR), dtype=np.int16)); T += .4
full = np.concatenate(pieces)
total = len(full) / SR
if total <= 1.0:
    die(f'built only {total:.2f}s of audio, refusing to continue')
with wave.open(f'{PM}/audio.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(full.tobytes())

# A dark halo under the word, because the gray glow alone could not hold white text over bright
# footage: a frame from the Dec 5 long read as white-on-gray where the canopy caught the sun.
HALO_ALPHA = 0.6


def draw_word(img, txt, font, x, y):
    """White Amiri with a blurred black halo, then the gray glow, then the letters.

    The halo darkens only the pixels around the letters, so the word keeps its edge over a bright
    sky or a sunlit canopy without a visible box or a scrim over the picture.
    """
    halo = Image.new('L', (W, H), 0)
    ImageDraw.Draw(halo).text((x, y), txt, font=font, fill=255)
    halo = halo.filter(ImageFilter.GaussianBlur(max(6, int(FONT_SIZE * 0.09))))
    img = Image.composite(Image.new('RGB', (W, H), (0, 0, 0)), img,
                          halo.point(lambda v: int(v * HALO_ALPHA)))
    gl = Image.new('RGB', (W, H), (0, 0, 0))
    ImageDraw.Draw(gl).text((x, y), txt, font=font, fill=(140, 140, 140))
    gl = gl.filter(ImageFilter.GaussianBlur(6))
    img = ImageChops.lighter(img, gl)
    ImageDraw.Draw(img).text((x, y), txt, font=font, fill=(255, 255, 255))
    return img

font = ImageFont.truetype(FONT, FONT_SIZE, layout_engine=ImageFont.Layout.RAQM)
Image.new('RGB', (W, H), (0, 0, 0)).save(f'{PM}/blank.png')
lst = []; cur = 0.0
for k, (txt, a0, a1) in enumerate(tl):
    a0 = max(a0, cur); a1 = max(a1, a0 + .05)
    if a0 > cur + .001:
        # hold the previous word through the gap: a blank frame mid-short reads as a stall
        lst.append((f's{k - 1:04d}.png' if k > 0 else 'blank.png', a0 - cur))
    img = Image.new('RGB', (W, H), (0, 0, 0)); d = ImageDraw.Draw(img)
    f = font
    bb = d.textbbox((0, 0), txt, font=f)
    if bb[2] - bb[0] > W - 60:
        f = ImageFont.truetype(FONT, int(FONT_SIZE * (W - 60) / (bb[2] - bb[0])),
                               layout_engine=ImageFont.Layout.RAQM)
        bb = d.textbbox((0, 0), txt, font=f)
    x = (W - (bb[2] - bb[0])) // 2 - bb[0]
    y = TEXT_CY - (bb[3] - bb[1]) // 2 - bb[1]
    img = draw_word(img, txt, f, x, y)
    if LABEL:
        lf = ImageFont.truetype(FONT, max(22, int(FONT_SIZE * 0.34)), layout_engine=ImageFont.Layout.RAQM)
        lb = d.textbbox((0, 0), LABEL, font=lf)
        lx = (W - (lb[2] - lb[0])) // 2 - lb[0]
        ly = int(H * 0.14) - (lb[3] - lb[1]) // 2 - lb[1]
        lgl = Image.new('RGB', (W, H), (0, 0, 0))
        ImageDraw.Draw(lgl).text((lx, ly), LABEL, font=lf, fill=(120, 120, 120))
        img = ImageChops.lighter(img, lgl.filter(ImageFilter.GaussianBlur(5)))
        ImageDraw.Draw(img).text((lx, ly), LABEL, font=lf, fill=(235, 235, 235))
    img.save(f'{PM}/s{k:04d}.png')
    lst.append((f's{k:04d}.png', a1 - a0)); cur = a1
if total > cur:
    lst.append((f's{len(tl) - 1:04d}.png' if tl else 'blank.png', total - cur))
# A Short's first frame is the first word, not a black screen: the lead-in silence is short
# enough that the intro blank only delayed the hook. Fold it into the first word's hold instead.
if lst and lst[0][0] == 'blank.png' and len(lst) > 1:
    lead = lst[0][1]
    lst = [(lst[1][0], lst[1][1] + lead)] + lst[2:]
blanks = sum(1 for n, _ in lst if n == 'blank.png')
if blanks > 1:
    die(f'{blanks} blank screens in the timeline; only the intro may be blank '
        '(a blank frame mid-video reads as a stall)')
with open(f'{PM}/list.txt', 'w') as fh:
    for n, d in lst:
        fh.write(f"file '{PM}/{n}'\nduration {d:.3f}\n")
    fh.write(f"file '{PM}/blank.png'\n")
m = Image.new('L', (MW, MH), 0)  # exactly the background inset, or alphamerge fails
ImageDraw.Draw(m).rounded_rectangle([0, 0, MW - 1, MH - 1], radius=RADIUS, fill=255)
m.save(f'{PM}/mask.png')
json.dump({'total': total, 'tl': tl}, open(f'{PM}/tl.json', 'w'), ensure_ascii=False)
print(json.dumps({'surah': S, 'ayahs': [A0, A1], 'total_s': round(total, 2),
                  'screens': len(tl), 'dir': PM, 'audio': AUDIO_DIR,
                  'align': os.path.basename(ALIGN)}, ensure_ascii=False))
print('prepped')
