"""Log the hourly YouTube view reads from a scrape file, one row per video.

Main, Dec 12: "سجّل أرقام المشاهدات في اللوج كل ساعة، بدل ما تتقرا بالعين مرة في اليوم."
Before this the views were read by eye once a day, so the log could not answer "how much did it
move since last hour" and the digest had to either skip the number or repeat an old one.

The read itself is browser work: run the scrape below on studio.youtube.com Content and save its
output. This turns that output into numbers_log rows, matching each video id to the post that
carries it, so slot and title come from posts.jsonl instead of from whoever typed the command.

  # in the browser (execute-js on the Content page):
  #   [...document.querySelectorAll('ytcp-video-row')].map(r => ({
  #     video: (r.querySelector('a[href*="/video/"]')||{}).href?.match(/video\\/([\\w-]{11})/)?.[1],
  #     title: r.innerText.split('\\n').filter(Boolean)[1] || '',
  #     views: (r.innerText.match(/([\\d,]+)\\s+views/)||[])[1] || null,
  #     comments: (r.innerText.match(/([\\d,]+)\\s+comments/)||[])[1] || null }))
  #   .filter(r => r.video)

  python3 hourly_numbers.py /tmp/views.json          # append a row per video
  python3 hourly_numbers.py /tmp/views.json --dry-run # show what would be written

Rules kept from numbers_log.py: a value that was not read is never written as 0. A row with no
number and nothing marked unread is refused, so an empty scrape cannot look like a zero reading.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numbers_log  # noqa: E402


def posts():
    path = os.path.join(HERE, 'posts.jsonl')
    out = []
    if os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def find_post(rows, video, title):
    """The post this video id belongs to: by id in the URL first, then by title."""
    for r in rows:
        if r.get('platform') == 'youtube' and video and video in str(r.get('url', '')):
            return r
    for r in rows:
        if r.get('platform') == 'youtube' and title and r.get('title', '').strip() == title.strip():
            return r
    return None


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    dry = '--dry-run' in argv
    if not args:
        print('usage: hourly_numbers.py SCRAPE.json [--dry-run]')
        return 2
    try:
        scraped = json.load(open(args[0], encoding='utf-8'))
    except (OSError, ValueError) as exc:
        print('cannot read %s: %s' % (args[0], exc))
        return 2
    if isinstance(scraped, dict):
        scraped = scraped.get('rows') or scraped.get('videos') or []
    known = posts()
    written = 0
    skipped = 0
    for item in scraped:
        video = (item.get('video') or '').strip()
        title = (item.get('title') or '').strip()
        views = item.get('views')
        comments = item.get('comments')
        if not video and not title:
            skipped += 1
            continue
        post = find_post(known, video, title)
        row = {'platform': 'youtube', 'video': video or None,
               'title': (post or {}).get('title') or title or None,
               'slot': (post or {}).get('slot') or None,
               'url': (post or {}).get('url') or None}
        row = {k: v for k, v in row.items() if v}
        unread = []
        if views is None or str(views).strip() == '':
            unread.append('views')
        else:
            row['views'] = views
        if comments is not None and str(comments).strip() != '':
            row['comments'] = comments
        if unread:
            row['unread'] = unread
        if 'views' not in row and not unread:
            skipped += 1
            continue
        if dry:
            print(json.dumps(row, ensure_ascii=False))
        else:
            if numbers_log.add(row) == 0:
                written += 1
            else:
                skipped += 1
    print('%d row(s) %s, %d skipped' % (written or len(scraped), 'previewed' if dry else 'logged', skipped))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
