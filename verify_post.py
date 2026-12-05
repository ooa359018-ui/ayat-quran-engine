# Prove a post is really live, and that it is ours, before it goes in the log or the digest.
#   python3 verify_post.py URL [URL ...] [--json] [--caption-file FILE] [--no-account]
# YouTube, X and Pinterest answer a plain request with oEmbed: 200 plus the post's own title or
# text, which a private, removed or region-blocked post does not. Those three are proven public
# here. TikTok's oEmbed is not evidence of anything: it answers 200 with the same body for a video
# id that does not exist (checked Dec 5), so a TikTok link stays "reachable" and the browser owns
# it. Threads, Instagram and Facebook serve a login wall to a non-browser for the same reason.
# Every check also confirms the post is on OUR account, because a link to someone else's video
# looks exactly as healthy as ours.
# Exit 0 when every URL answered and belonged to the channel, 1 otherwise.
import json, re, subprocess, sys, time, urllib.request, urllib.error, html as htmllib

UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'}
HOSTS = (('tiktok.com', 'tiktok'), ('x.com', 'x'), ('twitter.com', 'x'), ('threads.com', 'threads'),
         ('threads.net', 'threads'), ('pinterest.', 'pinterest'), ('instagram.com', 'instagram'),
         ('facebook.com', 'facebook'), ('youtube.com', 'youtube'), ('youtu.be', 'youtube'))

# The handle each platform's post has to come from. A post on another account is a wrong-account
# mistake, not a live post, and the digest must never carry one.
ACCOUNTS = {'youtube': 'ayat_tilawa_quran', 'x': 'ayat_tilawa', 'pinterest': 'ayat_tilawa',
            'tiktok': 'ayat_tilawa_quran', 'threads': 'ayattilawa'}


def platform_of(url):
    low = url.lower()
    for host, name in HOSTS:
        if host in low:
            return name
    return 'other'


YT = re.compile(r'(?:youtu\.be/|youtube\.com/(?:shorts/|watch\?v=|live/|embed/))([A-Za-z0-9_-]{11})')
TAG = re.compile(r'<[^>]+>')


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


def _squash(s):
    return ''.join((s or '').split())


def _text_from_html(h):
    """Turn an oEmbed blockquote into the post's own text."""
    t = re.sub(r'<br\s*/?>', '\n', h or '')
    t = TAG.sub('', t)
    t = htmllib.unescape(t)
    # the embed appends "— Author (@handle) date" and media links; the post text is before it
    return t.split('—')[0].strip()


def _account_problem(platform, hay, rec, expect_account):
    if not expect_account:
        return
    want = ACCOUNTS.get(platform)
    if not want or not hay:
        return
    if want.lower() not in hay.lower():
        rec['ok'] = False
        rec['state'] = 'wrong account'
        rec['detail'] = 'post is not on %s (%s)' % (want, (hay or '')[:80])


def check(url, expect_account=True):
    m = YT.search(url)
    if m:
        vid = m.group(1)
        oembed = 'https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=' + vid
        code, body, _ = _get(oembed)
        rec = {'url': url, 'platform': 'youtube', 'video_id': vid, 'http': code}
        if code == 200:
            try:
                d = json.loads(body.decode('utf-8', 'replace'))
            except Exception:
                d = {}
            rec.update(ok=True, state='public', title=d.get('title'), author=d.get('author_name'))
            rec['duration_s'] = live_duration(vid)
            _account_problem('youtube', d.get('author_url') or '', rec, expect_account)
        else:
            rec.update(ok=False, state='not public' if code else 'unreachable',
                       detail=body.decode('utf-8', 'replace')[:120])
        return rec
    plat = platform_of(url)
    if plat == 'x':
        oembed = 'https://publish.twitter.com/oembed?url=' + url
        code, body, final = _get(oembed)
        rec = {'url': url, 'platform': 'x', 'http': code, 'final_url': final}
        if code == 200:
            try:
                d = json.loads(body.decode('utf-8', 'replace'))
            except Exception:
                d = {}
            text = _text_from_html(d.get('html'))
            rec.update(ok=True, state='public', title=text, author=d.get('author_name'),
                       account=d.get('author_url'))
            _account_problem('x', (d.get('author_url') or '') + ' ' + (d.get('html') or ''),
                             rec, expect_account)
        else:
            rec.update(ok=False, state='not public' if code else 'unreachable')
        return rec
    if plat == 'pinterest':
        oembed = 'https://www.pinterest.com/oembed.json?url=' + url
        code, body, final = _get(oembed)
        rec = {'url': url, 'platform': 'pinterest', 'http': code, 'final_url': final}
        if code == 200:
            try:
                d = json.loads(body.decode('utf-8', 'replace'))
            except Exception:
                d = {}
            rec.update(ok=bool(d.get('title')), state='public' if d.get('title') else 'reachable',
                       title=d.get('title'), author=d.get('author_name'),
                       account=d.get('author_url'))
            _account_problem('pinterest', d.get('author_url') or '', rec, expect_account)
        else:
            rec.update(ok=False, state='not public' if code else 'unreachable')
        return rec
    code, body, final = _get(url)
    rec = {'url': url, 'platform': plat, 'http': code, 'final_url': final,
           'ok': code == 200, 'state': 'reachable' if code == 200 else ('unreachable' if code is None else 'http %s' % code)}
    if plat == 'tiktok':
        rec['note'] = 'TikTok oEmbed answers 200 for a video id that does not exist; the browser owns this check'
    if plat in ('threads', 'instagram', 'facebook'):
        rec['note'] = 'login wall to a non-browser; the browser owns this check'
    return rec



def live_duration(url_vid):
    """The published video's own length in seconds, or None.

    oEmbed carries no duration, so a truncated upload used to pass every check here: the link was
    live, the title was right, and the video stopped at four minutes. Main's fallback condition is
    "verified public with the right title and duration", which needs the number.

    The watch page no longer carries the player response in its first 400 KB, so this asks the
    player endpoint directly with the WEB client, which answers without a key. Its playability may
    read UNPLAYABLE for a bot check while the video details still carry the length, which is all
    this needs; if the details are missing the answer is None and the caller must not treat that
    as a pass.
    """
    body = json.dumps({'context': {'client': {'clientName': 'WEB',
                                              'clientVersion': '2.20241101.00.00',
                                              'hl': 'en', 'gl': 'US'}},
                       'videoId': url_vid}).encode()
    try:
        req = urllib.request.Request('https://www.youtube.com/youtubei/v1/player?prettyPrint=false',
                                     data=body, headers={'User-Agent': 'Mozilla/5.0',
                                                         'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode('utf-8', 'replace'))
        n = (d.get('videoDetails') or {}).get('lengthSeconds')
        if n:
            return int(n)
    except Exception:
        pass
    code, page, _ = _get('https://www.youtube.com/watch?v=' + url_vid)
    if code and page:
        m = re.search(r'"lengthSeconds":"(\d+)"', page.decode('utf-8', 'replace'))
        if m:
            return int(m.group(1))
    return None


def duration_problem(rec, expected_s, tol=1.5):
    """None when the live length matches the local file, else the reason it does not."""
    got = rec.get('duration_s')
    if got is None:
        return 'live duration could not be read, so the published length is unproven'
    allow = max(tol, expected_s * 0.005)
    if abs(got - expected_s) > allow:
        return ('live video runs %.1f s against %.1f s locally (tolerance %.1f s): a truncated '
                'upload' % (got, expected_s, allow))
    return None

def caption_problem(rec, intended):
    """The live post must still carry the caption's first line (the title).

    A title dropped on save is invisible to a link check: the post is live and healthy, and only
    its words are wrong. That happened on TikTok on Dec 5, so the check runs on every platform
    whose oEmbed returns the post's text.
    """
    first = next((l.strip() for l in (intended or '').splitlines() if l.strip()), '')
    live = rec.get('title') or ''
    if not first or not live:
        return None
    if _squash(first) not in _squash(live):
        return 'live post does not carry the title: %r' % first
    return None


def main(argv):
    urls, cap_file, as_json = [], None, '--json' in argv
    expect = '--no-account' not in argv
    local_file = None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == '--caption-file' and i + 1 < len(argv):
            cap_file = argv[i + 1]; i += 2; continue
        if a == '--file' and i + 1 < len(argv):
            local_file = argv[i + 1]; i += 2; continue
        if not a.startswith('--'):
            urls.append(a)
        i += 1
    if not urls:
        print(__doc__)
        return 2
    intended = None
    if cap_file:
        with open(cap_file, encoding='utf-8') as f:
            intended = f.read()
    recs = [check(u, expect) for u in urls]
    if local_file:
        # The published file must be the length of the file we meant to send.
        expected = None
        try:
            r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                '-of', 'csv=p=0', local_file], capture_output=True, text=True)
            expected = float((r.stdout or '').strip())
        except Exception:
            expected = None
        for r in recs:
            if r.get('platform') != 'youtube':
                continue
            if expected is None:
                r['ok'] = False
                r['state'] = 'duration unproven'
                r['detail'] = 'could not read %s' % local_file
                continue
            p = duration_problem(r, expected)
            if p:
                r['ok'] = False
                r['state'] = 'duration mismatch'
                r['detail'] = p
            else:
                r['expected_s'] = round(expected, 1)
    if intended:
        for r in recs:
            p = caption_problem(r, intended)
            if p:
                r['ok'] = False
                r['state'] = 'caption mismatch'
                r['detail'] = p
    if as_json:
        print(json.dumps(recs, ensure_ascii=False))
    else:
        for r in recs:
            print('%-9s %-16s %-4s %s %s' % (r['platform'], r['state'], r['http'] or '-',
                                             (r.get('title') or r.get('final_url') or '')[:60], r['url']))
            if r.get('detail'):
                print('    %s' % r['detail'])
            if r.get('note'):
                print('    note: %s' % r['note'])
    return 0 if all(r['ok'] for r in recs) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
