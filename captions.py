# Caption/title builder, per platform.
#   python captions.py "اسم السورة" "الآيات" [full|short] [part N/M] [youtube-url]
# - YouTube title: 100 chars max, rotating hook so titles do not all read the same.
# - Shorts get #shorts; full surahs get a longer description.
# - X caption stays under 280 characters (a link counts as 23).
import sys, json, os, hashlib

TAGS = '#قرآن #تلاوة #آيات #عبدالباسط #quran'
HOOKS = ['تلاوة تريح القلب', 'تلاوة خاشعة', 'اسمع وارتح', 'من أجمل ما سمعت', 'لحظات سكينة', 'تلاوة هادئة قبل النوم']
TITLE_MAX = 100
X_MAX = 280


def hook_for(key):
    return HOOKS[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(HOOKS)]


def build(name, ref, kind='short', part=None, url=None):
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
        title = title[:TITLE_MAX - 3] + '...'
    yt_tags = TAGS + (' #shorts' if kind != 'full' else '')
    yt_desc = f'{title}\n\nتلاوة بصوت الشيخ {reciter} رحمه الله.\n{yt_tags}'
    tiktok = f'{title}\n{TAGS}'
    x = f'سورة {name} {ref}\n{hook}\n{TAGS}'
    if url:
        x += f'\n{url}'
    if len(x) > X_MAX:
        x = x[:X_MAX]
    return {'title': title, 'youtube_description': yt_desc, 'tiktok': tiktok, 'x': x}


if __name__ == '__main__':
    a = sys.argv
    kind = a[3] if len(a) > 3 and a[3] in ('full', 'short') else 'short'
    part = a[5] if len(a) > 5 and a[4] == 'part' else None
    url = a[-1] if a[-1].startswith('http') else None
    out = build(a[1], a[2], kind, part, url)
    for k, v in out.items():
        print(f'--- {k} ---\n{v}')
