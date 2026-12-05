# One place for canvas geometry, so the builder, the background render and the ffmpeg chain
# cannot drift apart. Default is the 16:9 long-form canvas; AYAT_ASPECT=vertical switches the
# whole pipeline to 1080x1920 for Shorts / TikTok, where 16:9 uploads were being shown as
# pillarboxed landscape and never reached the Shorts feed at all.
#
#   from geom import CW, CH, W, H, MX, MY, RADIUS, FONT_SIZE, TEXT_CY
#
# CW x CH  full canvas            W x H  the rounded footage inset inside it
# MX, MY   inset offset           RADIUS corner radius of the inset
# FONT_SIZE base Amiri size       TEXT_CY vertical centre of the ayah text
import os

VERTICAL = os.environ.get('AYAT_ASPECT', 'landscape').strip().lower() in (
    'vertical', '9:16', 'short', 'shorts', 'v')

if VERTICAL:
    CW, CH = 1080, 1920
    MX, MY = 18, 21
    W, H = CW - 2 * MX, CH - 2 * MY          # 1044 x 1878
    RADIUS = 64
    FONT_SIZE = 150  # vertical frames are mostly 1-2 words: 84pt looked lost on 1080 wide
    # 0.44 keeps the words clear of the caption and button stack TikTok and Shorts paint
    # over the bottom third of the frame, and clear of the top search bar.
    TEXT_CY = int(CH * 0.44)
else:
    CW, CH = 1024, 576
    MX, MY = 18, 21
    W, H = 988, 534
    RADIUS = 64
    # 78 was set for a desktop window. A 16:9 long is watched on a phone held upright, where the
    # picture is a third of the screen and a single word at 78px is a speck; 118 keeps one word
    # reading at a glance. The builder still shrinks a word wider than the inset.
    FONT_SIZE = 118
    TEXT_CY = CH // 2
