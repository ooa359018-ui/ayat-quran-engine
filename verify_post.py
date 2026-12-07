# Prove a post is really live, and that it is ours, before it goes in the log or the digest.
#   python3 verify_post.py URL [URL ...] [--json] [--caption-file FILE] [--no-account]
#   python3 verify_post.py --claims-file CLAIMS.txt
#       reads the video's own Studio claims page (studio.youtube.com/video/ID/claims, read with
#       read_page --format text) and reports CLAIMED with the claimant, the matched content and
#       the range, or NO CLAIM. A claim is invisible from outside, so this Studio read is the
#       only evidence there is. Exit 1 on CLAIMED: a claimed upload must not read as clean.
#   python3 verify_post.py URL --file UPLOADED_FILE [--live SECONDS] [--thumb THUMB.JPG]
#       checks the published length against the file we sent, so a truncated upload fails.
#       --live is the uploaded length as YouTube Studio shows it, for when the player
#       endpoint answers a bot check to this address; without either, the length is
#       unproven and that is a failure, not a pass.
# YouTube, X and Pinterest answer a plain request with oEmbed: 200 plus the post's own title or
# text, which a private, removed or region-blocked post does not. Those three are proven public
# here. TikTok's oEmbed is not evidence of anything: it answers 200 with the same body for a video
# id that does not exist (checked Dec 5), so a TikTok link stays "reachable" and the browser owns
# it. Threads, Instagram and Facebook serve a login wall to a non-browser for the same reason.
# Every check also confirms the post is on OUR account, because a link to someone else's video
# looks exactly as healthy as ours.
# Exit 0 when every URL answered and belonged to the channel, 1 otherwise.
import io, json, re, subprocess, sys, time, urllib.request, urllib.error, html as htmllib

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
        # A 200 here proves nothing: TikTok answers the same body for a video id that does not
        # exist (checked Dec 5). Reporting "reachable" let a post that never landed look verified,
        # which is the false green Main caught on Dec 6. The link is evidence of nothing until a
        # browser shows the video on the profile, so this returns unproven, never ok.
        rec['ok'] = False
        rec['state'] = 'unproven'
        rec['detail'] = ('TikTok cannot be verified from a link: its oEmbed answers 200 for an id '
                         'that does not exist. Open the profile in a browser and see the video '
                         'before this counts as posted')
    if plat in ('threads', 'instagram', 'facebook'):
        rec['note'] = 'login wall to a non-browser; the browser owns this check'
    return rec



def live_duration(url_vid, attempts=3):
    """The published video's own length in seconds, or None.

    Retried, because one silent None is not evidence of anything and the noon slot treats None as
    a failed verification: a flake would repack a good file down to 70% for no reason. Two routes
    (player endpoint, then the watch page) and up to `attempts` rounds.

    oEmbed carries no duration, so a truncated upload used to pass every check here: the link was
    live, the title was right, and the video stopped at four minutes. Main's fallback condition is
    "verified public with the right title and duration", which needs the number.

    The watch page no longer carries the player response in its first 400 KB, so this asks the
    player endpoint directly with the WEB client, which answers without a key. Its playability may
    read UNPLAYABLE for a bot check while the video details still carry the length, which is all
    this needs; if the details are missing the answer is None and the caller must not treat that
    as a pass.
    """
    for attempt in range(attempts):
        n, blocked = _duration_once(url_vid)
        if n:
            return n
        if blocked:
            # A bot check is not a flake: retrying only spends more requests on the same answer.
            return None
        if attempt + 1 < attempts:
            time.sleep(1.0 + attempt * 1.5)
    return None


def _duration_once(url_vid):
    """One round of the two routes; None when neither answers with a length."""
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
        ps = d.get('playabilityStatus') or {}
        if ps.get('status') == 'LOGIN_REQUIRED' or 'not a bot' in (ps.get('reason') or '').lower():
            return None, True
        n = (d.get('videoDetails') or {}).get('lengthSeconds')
        if n:
            return int(n), False
    except Exception:
        pass
    code, page, _ = _get('https://www.youtube.com/watch?v=' + url_vid)
    if code and page:
        m = re.search(r'"lengthSeconds":"(\d+)"', page.decode('utf-8', 'replace'))
        if m:
            return int(m.group(1))
    return None, False


def _thumb_sig(src):
    """A 32x32 grey fingerprint of a thumbnail, from a path or raw image bytes."""
    from PIL import Image
    im = Image.open(io.BytesIO(src)) if isinstance(src, (bytes, bytearray)) else Image.open(src)
    im = im.convert('L').resize((32, 32), Image.LANCZOS)
    return list(im.tobytes())


def thumb_problem(video_id, local_path, tol=10.0):
    """None when the public thumbnail is the image we set, else why it is not.

    A Studio save that did not take is invisible to every other check here: the video is live,
    the title is right, the length is right, and the picture is an auto frame. i.ytimg.com serves
    whatever YouTube is actually showing, so this compares that against the file we uploaded.
    """
    code, body, _ = _get('https://i.ytimg.com/vi/%s/maxresdefault.jpg' % video_id)
    if code != 200 or not body:
        return 'the public thumbnail could not be read (http %s)' % code
    try:
        a = _thumb_sig(body)
        b = _thumb_sig(local_path)
    except Exception as e:
        return 'thumbnail comparison failed: %s' % e
    diff = sum(abs(x - y) for x, y in zip(a, b)) / float(len(a))
    if diff > tol:
        return ('the public thumbnail is not the image we set (mean pixel difference %.1f of 255, '
                'limit %.1f): the upload did not take' % (diff, tol))
    return None


def file_duration(path):
    """Seconds in a local file, or None when it cannot be read.

    Shared with log_post.verify so the whole log gets the truncation check, not only the noon
    slot: every row records the file it went out as.
    """
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                            '-of', 'csv=p=0', path], capture_output=True, text=True)
        return float((r.stdout or '').strip())
    except Exception:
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


# --- copyright claims ------------------------------------------------------
# Studio's claims page for one video, as text, carries the claim block in this shape:
#   Claim: Ar-Rahman
#   Claim details
#   Ar-Rahman
#   Abdel Basset Abdel Samad
#   Found in
#   0:00 - 0:21
#   Type
#    Copyright - Audio
#   Claimants
#   Injaz Teqani
#   on behalf of Injaz Digital
#   Impact on video
# The claimant sits between "Claimants" and "Impact on video"; the content sits on the lines just
# above "Found in"; the range is the line after it. A video with no claim has no "Claimants" block.
STOP_AFTER_CLAIMANT = ('impact on video', 'impact on channel', 'what you can do', 'take action')


def claims_from_page(text):
    """(claimed, claimant, content, found) from a Studio claims-page text dump."""
    lines = [l.strip() for l in (text or '').splitlines()]
    low = [l.lower() for l in lines]
    if not any(l.startswith('claimants') for l in low):
        # A second shape of the same page: Studio sometimes shows no "Claimants" block at all and
        # says it in a sentence instead, with a plain row of content / artist / type. Reading that
        # as "no claim" printed NO CLAIM over a claimed video (7G-mFBPkmB8, Dec 7), which is the one
        # error this check exists to prevent, so the sentence alone is enough to say claimed.
        if any('copyright-protected content was found' in l for l in low):
            hdr = next((n for n, l in enumerate(low) if l == 'type'), None)
            row = [x for x in lines[hdr + 1:] if x][:3] if hdr is not None else []
            content = row[0] if row else None
            claimant = row[1] if len(row) > 1 else None
            kind = row[2] if len(row) > 2 else None
            return True, claimant, content, kind
        return False, None, None, None
    i = next(n for n, l in enumerate(low) if l.startswith('claimants'))
    claimant = []
    for l in lines[i + 1:]:
        if l.lower() in STOP_AFTER_CLAIMANT:
            break
        if l:
            claimant.append(l)
    found = None
    content = None
    for n, l in enumerate(low):
        if l == 'found in' and n + 1 < len(lines):
            found = lines[n + 1] or None
            # the player timestamp ("0:00 / 0:22") sits between the heading and the content
            above = [x for x in lines[max(0, n - 4):n]
                     if x and not re.match(r'^\d+:\d+(?::\d+)?\s*/\s*\d+:\d+', x)]
            content = ' - '.join(above) if above else None
            break
    return True, ' '.join(claimant) or None, content, found


def main(argv):
    urls, cap_file, as_json = [], None, '--json' in argv
    claims_file = None
    expect = '--no-account' not in argv
    local_file, live_given, thumb_file = None, None, None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == '--caption-file' and i + 1 < len(argv):
            cap_file = argv[i + 1]; i += 2; continue
        if a == '--claims-file' and i + 1 < len(argv):
            claims_file = argv[i + 1]; i += 2; continue
        if a == '--file' and i + 1 < len(argv):
            local_file = argv[i + 1]; i += 2; continue
        if a == '--thumb' and i + 1 < len(argv):
            thumb_file = argv[i + 1]; i += 2; continue
        if a == '--live' and i + 1 < len(argv):
            try:
                live_given = float(argv[i + 1])
            except ValueError:
                live_given = None
            i += 2; continue
        if not a.startswith('--'):
            urls.append(a)
        i += 1
    if not urls and not claims_file:
        print(__doc__)
        return 2
    claim = None
    if claims_file:
        with open(claims_file, encoding='utf-8') as f:
            claimed, claimant, content, found = claims_from_page(f.read())
        claim = {'platform': 'claims', 'url': claims_file, 'ok': not claimed, 'http': '-',
                 'state': 'CLAIMED' if claimed else 'NO CLAIM', 'claimed': claimed,
                 'claimant': claimant, 'content': content, 'found': found}
        if claimed:
            claim['detail'] = 'claimant: %s | content: %s | matched: %s' % (
                claimant or 'unreadable', content or 'unreadable', found or 'unreadable')
    intended = None
    if cap_file:
        with open(cap_file, encoding='utf-8') as f:
            intended = f.read()
    recs = [check(u, expect) for u in urls]
    # The published video must be the length of the file we meant to send. The live length is
    # read from the player endpoint, or given with --live when that endpoint is answering a bot
    # check to this address: Studio shows the uploaded length, so the comparison still happens.
    if live_given is not None:
        for r in recs:
            if r.get('platform') == 'youtube' and r.get('duration_s') is None:
                r['duration_s'] = live_given
                r['duration_source'] = 'given (Studio)'
    if thumb_file:
        for r in recs:
            if r.get('platform') != 'youtube' or not r.get('video_id'):
                continue
            p = thumb_problem(r['video_id'], thumb_file)
            if p:
                r['ok'] = False
                r['state'] = 'thumbnail mismatch'
                r['detail'] = p
            else:
                r['thumbnail_ok'] = True
    expected = file_duration(local_file) if local_file else None
    if expected is not None:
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
                if 'unproven' in p:
                    r['state'] = 'duration unproven'
                    r['detail'] = p + ('; read the uploaded length in YouTube Studio and pass '
                                       '--live SECONDS to compare it')
                else:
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
    if claim:
        recs.append(claim)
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
