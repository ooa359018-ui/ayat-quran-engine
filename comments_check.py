# Turn one platform's comment-page text into the exact line the digest carries.
#
#   python3 comments_check.py --platform youtube --file /tmp/ytc.txt
#   tools cloud_browser read-page ... | python3 comments_check.py --platform tiktok
#
# Why this exists: Main's rule from Dec 6 is that a page which did not render is not zero
# comments. A sign-in wall, an empty shell, a spinner or a bot check all look like "nothing
# there" to a reader in a hurry, and the digest then reports a quiet inbox that was never read.
# So the page text goes through here, and "no comments" is only printed when the page actually
# showed its list or said there were none. Anything else prints UNREADABLE with the reason.
#
# Exit 0 when the platform was readable, 3 when it was not: a caller can refuse to write a zero.
import re, sys

WALL = (
    "you don't have permission", 'you do not have permission', 'oops, something went wrong',
    'access denied', 'too many requests', 'rate limit', 'verify you are human',
    'unusual traffic', 'sign in to continue', 'log in to continue', 'please sign in',
    'something went wrong', 'try again later', 'captcha',
)

EMPTY = (
    'no comments yet', 'no comments found', 'no comments', 'be the first to comment',
    'no activity yet', 'nothing to see here', 'no new notifications', 'no notifications',
)

COUNT = re.compile(r'(\d[\d,]*)\s+(?:new\s+)?(?:unread\s+)?comments?\b', re.I)


def classify(text):
    """('wall', marker) | ('empty', None) | ('count', n) | ('unknown', None).

    A wall is checked first: a page can carry the word "comments" in its own error text, and
    reading that as a count is how a broken page becomes a number.
    """
    t = (text or '').lower()
    for m in WALL:
        if m in t:
            return ('wall', m)
    for m in EMPTY:
        if m in t:
            return ('empty', None)
    hit = COUNT.search(text or '')
    if hit:
        n = int(hit.group(1).replace(',', ''))
        return ('count', n)
    return ('unknown', None)


def line(platform, state, n=None):
    """The digest line, and never a zero the page did not show."""
    if state == 'wall':
        return '%s: UNREADABLE (%s on the page)' % (platform, n)
    if state == 'empty':
        return '%s: checked, no comments' % platform
    if state == 'count':
        return '%s: checked, %s on screen' % (platform, n)
    return '%s: UNREADABLE (page showed neither a comment list nor a zero)' % platform


def main(argv):
    platform, path = 'platform', None
    i = 1
    while i < len(argv):
        if argv[i] == '--platform' and i + 1 < len(argv):
            platform = argv[i + 1]; i += 2; continue
        if argv[i] == '--file' and i + 1 < len(argv):
            path = argv[i + 1]; i += 2; continue
        i += 1
    text = open(path, encoding='utf-8', errors='ignore').read() if path else sys.stdin.read()
    state, extra = classify(text)
    print(line(platform, state, extra))
    return 0 if state in ('empty', 'count') else 3


if __name__ == '__main__':
    sys.exit(main(sys.argv))
