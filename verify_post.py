# Prove a post is really live before it goes in the log or the digest.
#   python3 verify_post.py URL [URL ...] [--json]
# YouTube is the one platform that answers honestly to a plain request: oEmbed returns 200 with
# the title only for a public, playable video, and 401/404 for private, removed or region-blocked
# ones. TikTok, X, Threads and Pinterest serve a login wall to anything that is not a browser, so
# for those a 200 means "reachable", not "public"; the browser check still owns those.
# Exit 0 when every URL answered, 1 when any did not.
import json, re, sys, time, urllib.request, urllib.error

UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'}
HOSTS = (('tiktok.com', 'tiktok'), ('x.com', 'x'), ('twitter.com', 'x'), ('threads.com', 'threads'),
         ('threads.net', 'threads'), ('pinterest.', 'pinterest'), ('instagram.com', 'instagram'),
         ('facebook.com', 'facebook'), ('youtube.com', 'youtube'), ('youtu.be', 'youtube'))


def platform_of(url):
    low = url.lower()
    for host, name in HOSTS:
        if host in low:
            return name
    return 'other'


YT = re.compile(r'(?:youtu\.be/|youtube\.com/(?:shorts/|watch\?v=|live/|embed/))([A-Za-z0-9_-]{11})')


def _get(url, tries=3):
    last = None
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20)
            return r.getcode(), r.read(400000), r.geturl()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404, 410):
                return e.code, b'', url
        except Exception as e:            # network hiccup: retry with a short backoff
            last = e
        time.sleep(2 + 3 * i)
    return None, str(last).encode()[:200], url


def check(url):
    m = YT.search(url)
    if m:
        vid = m.group(1)
        oembed = 'https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=' + vid
        code, body, _ = _get(oembed)
        rec = {'url': url, 'platform': 'youtube', 'video_id': vid, 'http': code}
        if code == 200:
            try:
                d = json.loads(body.decode('utf-8', 'replace'))
                rec.update(ok=True, state='public', title=d.get('title'), author=d.get('author_name'))
            except Exception:
                rec.update(ok=True, state='public')
        else:
            rec.update(ok=False, state='not public' if code else 'unreachable', detail=body.decode('utf-8', 'replace')[:120])
        return rec
    code, body, final = _get(url)
    return {'url': url, 'platform': platform_of(url), 'http': code, 'final_url': final,
            'ok': code == 200, 'state': 'reachable' if code == 200 else ('unreachable' if code is None else 'http %s' % code)}


def main(argv):
    urls = [a for a in argv[1:] if not a.startswith('--')]
    as_json = '--json' in argv
    if not urls:
        print(__doc__)
        return 2
    recs = [check(u) for u in urls]
    if as_json:
        print(json.dumps(recs, ensure_ascii=False))
    else:
        for r in recs:
            print('%-9s %-11s %-4s %s %s' % (r['platform'], r['state'], r['http'] or '-',
                                             (r.get('title') or r.get('final_url') or '')[:60], r['url']))
    return 0 if all(r['ok'] for r in recs) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
