"""Is a finished thumbnail's text band dark enough for white Amiri?

One rule, two callers: thumb.py applies it before it writes an image, and prep.py applies it
when a long slot certifies. Without the second, the gate only ever saw thumbnails the tool made:
a thumbnail built by hand, replaced later, or copied from a video frame could sit on the channel
with white text over a bright patch and nothing would say so.
"""
from PIL import Image, ImageStat

W, H = 1280, 720
BAND_TOP, BAND_BOTTOM = int(H * 0.28), int(H * 0.78)
LUMA_MAX = 0.34   # mean brightness behind the words
P95_MAX = 0.62    # one bright patch spoils the glyphs even when the mean is dark


def band_stats(path):
    """(mean, p95) of the text band, 0..1 each."""
    grey = Image.open(path).convert('L')
    if grey.size != (W, H):
        grey = grey.resize((W, H))
    grey = grey.crop((0, BAND_TOP, W, BAND_BOTTOM))
    mean = ImageStat.Stat(grey).mean[0] / 255
    hist = grey.histogram()
    total = sum(hist) or 1
    seen, p95 = 0, 0.0
    for v in range(256):
        seen += hist[v]
        if seen >= total * 0.95:
            p95 = v / 255
            break
    return mean, p95


def problem(path):
    """None when the thumbnail passes, else why it does not."""
    mean, p95 = band_stats(path)
    if mean > LUMA_MAX:
        return 'text band too bright (%.2f > %.2f): white Amiri will not hold' % (mean, LUMA_MAX)
    if p95 > P95_MAX:
        return 'bright patch behind the words (p95 %.2f > %.2f)' % (p95, P95_MAX)
    return None
