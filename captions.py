# Caption/title builder, per platform.
#   python3 captions.py "اسم السورة" "الآيات" [full|short] [part N/M] [youtube-url]
# - YouTube title: 100 chars max, rotating hook so titles do not all read the same.
# - Shorts get #shorts; full surahs get a longer description.
# - X caption stays under 280 characters, counting a link as 23 (t.co) and never
#   cutting a word in half.
import sys, hashlib, re

# A caption must read like a title, never like a file name. These patterns are
# what leaked before (TikTok kept the uploaded file name as a caption prefix),
# so any caption carrying one is refused at build time.
SLUG_PATTERNS = (
    (r'_v\d+', 'version suffix like _v1'),
    (r'\.(mp4|mov|m4v|webm|jpg|jpeg|png|webp)', 'file extension'),
    (r'\b(?=[a-z0-9]*[a-z])[a-z0-9]+[-_][a-z0-9]+\b', 'hyphenated/underscored slug'),
)


def check_caption(text, where='caption'):
    """Refuse a caption that carries a file name or slug, a repeated hashtag, or a newline."""
    if 'tiktok' in where and '\n' in text.strip():
        raise SystemExit(
            'caption check failed (tiktok): the caption carries a line break; the Studio field '
            'keeps only the last line, so the title would be dropped')
    for pat, why in SLUG_PATTERNS:
        m = re.search(pat, text)
        if m:
            raise SystemExit(f'caption check failed ({where}): found {m.group(0)!r} ({why})')
    # A caption typed into an RTL field character by character can come back with
    # the hashtag block repeated and the title reversed. A tag that appears twice
    # means the field, not the intended text, is what got stored.
    tags = re.findall(r'#[^\s#]+', text)
    dupes = sorted({t for t in tags if tags.count(t) > 1})
    if dupes:
        raise SystemExit(
            f'caption check failed ({where}): hashtag repeated {dupes[0]!r} '
            '(the field stored the tag block more than once)')
    # Main, Dec 6: two Dec 5 posts went out with hashtags only and no title, and the Dec 4 12:05
    # caption came out duplicated and garbled. A tag block is not a caption: the title is the part
    # a viewer reads, and it has to be there in words, not only in tags.
    body = _MARKS.sub('', re.sub(r'#[^\s#]+', ' ', text))
    words = [w for w in re.split(r'[^\w\u0600-\u06FF]+', body) if w]
    if len(' '.join(words)) < 8:
        raise SystemExit(
            f'caption check failed ({where}): no title, the caption is only hashtags or '
            'punctuation (%r)' % (text.strip()[:60],))
    # The same block twice is the duplicate that shipped on Dec 4, whether it repeats as two
    # identical lines or as the whole text written out twice.
    lines = [l.strip() for l in text.strip().split('\n') if l.strip()]
    twice = [l for l in lines if len(l) > 5 and lines.count(l) > 1]
    if twice:
        raise SystemExit(
            f'caption check failed ({where}): the line {twice[0][:40]!r} appears more than once')
    flat = ' '.join(text.split())
    half = len(flat) // 2
    if half > 10 and flat[:half].strip() == flat[half:].strip():
        raise SystemExit(
            f'caption check failed ({where}): the whole caption is written twice')
    return text

# Every name.txt in a surah folder holds the display form, 'سُورَةُ الرَّحۡمَٰن', so the
# leading surah word arrives with diacritics between its letters and the plain-substring
# guard below never saw it: on Dec 5 the Ar-Rahman captions came out 'سورة سُورَةُ الرَّحۡمَٰن'.
# Matched letter by letter with the marks allowed in between, then stripped.
_SURAH_WORD = re.compile(r'^س[\u064B-\u065F\u0670]*و[\u064B-\u065F\u0670]*ر[\u064B-\u065F\u0670]*ة[\u064B-\u065F\u0670]*\s+')
_MARKS = re.compile(r'[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]')


def bare_name(name):
    """The surah name with any leading سورة stripped, diacritics or not."""
    return _SURAH_WORD.sub('', (name or '').strip(), count=1).strip()


def check_name(name):
    """The name slot takes the surah name and nothing else.

    On Dec 5 a full title was passed where the name goes, and the caption came out
    'سورة سورة الجاثية 1-37 short': the doubled سورة came from the template, and the
    English word 'short' landed inside the Arabic because the kind argument slid into
    the name slot. A surah name is Arabic letters and spaces - no digits, no ASCII, no
    pipe, and never the word سورة, which the template already writes.
    """
    n = bare_name(name)
    if not n:
        raise SystemExit('caption build failed: empty surah name')
    if 'سورة' in _MARKS.sub('', n):
        raise SystemExit(
            "caption build failed: name %r already contains 'سورة' (pass the surah name only, "
            'the template adds سورة)' % n)
    m = re.search(r'[A-Za-z0-9|/]', n)
    if m:
        raise SystemExit(
            'caption build failed: name %r contains %r (pass the surah name only; '
            'kind, verses and part are separate arguments)' % (n, m.group(0)))
    return n


TAGS = '#قرآن #تلاوة #آيات #عبدالباسط #quran'
HOOKS = ['تلاوة تريح القلب', 'تلاوة خاشعة', 'اسمع وارتح', 'من أجمل ما سمعت', 'لحظات سكينة',
         'تلاوة هادئة قبل النوم', 'صوت يطمئن القلب', 'تلاوة في السحر', 'خير ما تسمع اليوم',
         'راحة للقلب', 'تلاوة بصوت خالد', 'دقائق من السكينة']
TITLE_MAX = 100
X_MAX = 280
URL_WEIGHT = 23


def hook_for(key):
    return HOOKS[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(HOOKS)]


def _x_len(text):
    """X counts every link as 23 characters, whatever its real length."""
    n = 0
    for tok in text.split():
        n += 1 + (URL_WEIGHT if tok.startswith('http') else len(tok))
    return n


def _cut_words(text, limit):
    """Trim to the last whole word inside `limit` characters."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sp = cut.rfind(' ')
    return (cut[:sp] if sp > limit // 2 else cut).rstrip()


def build(name, ref, kind='short', part=None, url=None, credit=None):
    """Build the four captions. `credit` is the attribution the audio's licence requires
    (aaqib_audio.credit_for), appended where a reader will see it. A share-alike recording that
    ships without it is a licence breach, so the caller passes it rather than remembering."""
    name = check_name(name)
    reciter = 'عبدالباسط عبدالصمد'
    hook = hook_for(f'{name}{ref}{part}')
    if kind == 'full':
        base = f'سورة {name} كاملة'
        if part:
            base += f' (الجزء {part})'
        title = f'{base} | {hook} | {reciter}'
    else:
        title = f'سورة {name} {ref} | {hook} | {reciter}'
    if len(title) > TITLE_MAX:
        title = _cut_words(title, TITLE_MAX - 3) + '...'
    yt_tags = TAGS + (' #shorts' if kind != 'full' else '')
    yt_desc = f'{title}\n\nتلاوة بصوت الشيخ {reciter} رحمه الله.\n{yt_tags}'
    if credit:
        yt_desc = f'{yt_desc}\n{credit}'
    # One line, always. The Studio caption field keeps only the last line of a value that
    # contains a line break, which is how the noon long lost its title on Dec 5.
    tiktok = f'{title} {TAGS}'
    body = f'سورة {name} {ref}\n{hook}\n{TAGS}'
    if credit:
        body = f'{body}\n{credit}'
    x = body + (f'\n{url}' if url else '')
    if _x_len(x) > X_MAX:
        room = X_MAX - (_x_len(url) + 1 if url else 0)
        body = _cut_words(body, max(room, 40))
        x = body + (f'\n{url}' if url else '')
    out = {'title': title, 'youtube_description': yt_desc, 'tiktok': tiktok, 'x': x}
    for k, v in out.items():
        check_caption(v, k)
        if _MARKS.sub('', v).count('سورة') > 1:
            raise SystemExit(
                'caption build failed: %s carries the surah word more than once (%r)' % (k, v.splitlines()[0]))
    return out


def compare_caption(intended, field, where='caption'):
    """Read-back check: the field must hold the intended caption, in order.

    A correct-looking field is not a correct post. On Dec 5 TikTok's post-edit page
    showed the whole caption and saved only the last line, and per-keystroke typing
    into an RTL field stored the text in reverse character order. Both show up here.
    """
    squash = lambda s: ''.join(s.split())
    if squash(intended) == squash(field):
        return 'caption matches'
    check_caption(field, where)
    if squash(field)[::-1] == squash(intended):
        raise SystemExit(
            f'caption read-back failed ({where}): field stored the text in reverse order')
    missing = [ln.strip() for ln in intended.splitlines() if ln.strip() and ln.strip() not in field]
    if missing:
        raise SystemExit(f'caption read-back failed ({where}): field is missing {missing[0]!r}')
    extra = [ln.strip() for ln in field.splitlines() if ln.strip() and ln.strip() not in intended]
    if extra:
        raise SystemExit(f'caption read-back failed ({where}): field has extra {extra[0]!r}')
    raise SystemExit(f'caption read-back failed ({where}): field does not match the intended text')


if __name__ == '__main__' and sys.argv[1:2] == ['--write-day']:
    # Write the four caption files a slot checks for, instead of pasting them in by hand.
    # A day's captions used to be typed into four files with nothing checking them until the
    # board ran, which is how a caption carrying a file name reached a post.
    import os
    a = sys.argv[2:]
    opt = {k: v for k, v in (x.lstrip('-').split('=', 1) for x in a if x.startswith('--') and '=' in x)}
    day, name, ayahs = opt.get('day'), opt.get('name'), opt.get('ayahs')
    if not (day and name and ayahs):
        raise SystemExit('usage: captions.py --write-day --day=2026-12-11 --name=الكهف --ayahs=1-110 [--prefix=long] [--url=URL]')
    prefix = opt.get('prefix', 'long')
    kind = 'short' if prefix.startswith('s') else 'full'
    out = build(name, ayahs, kind, None, opt.get('url'))
    d = '/downloads/ayat/captions'
    os.makedirs(d, exist_ok=True)
    wrote = []
    for field, text in out.items():
        check_caption(text, '%s %s' % (prefix, field))
        path = '%s_%s_%s.txt' % (os.path.join(d, day), prefix, field)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text.strip() + '\n')
        wrote.append(path)
    for path in wrote:
        print(path)
    sys.exit(0)

if __name__ == '__main__' and sys.argv[1:2] == ['--check']:
    check_caption(sys.argv[2])
    print('caption ok')
    sys.exit(0)

if __name__ == '__main__' and sys.argv[1:2] == ['--compare']:
    with open(sys.argv[2], encoding='utf-8') as f:
        intended_text = f.read()
    print(compare_caption(intended_text, sys.argv[3]))
    sys.exit(0)

if __name__ == '__main__':
    a = sys.argv
    kind = a[3] if len(a) > 3 and a[3] in ('full', 'short') else 'short'
    part = a[5] if len(a) > 5 and a[4] == 'part' else None
    url = a[-1] if a[-1].startswith('http') else None
    out = build(a[1], a[2], kind, part, url)
    for k, v in out.items():
        print(f'--- {k} ---\n{v}')
