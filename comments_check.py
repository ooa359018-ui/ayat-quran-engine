# Turn one platform's comment-page text into the exact line the digest carries.
#
#   python3 comments_check.py --platform youtube --file /tmp/ytc.txt
#   tools cloud_browser read-page ... | python3 comments_check.py --platform tiktok
#   python3 comments_check.py --platform x --file /tmp/x.txt --rendered Notifications --rendered Timeline
#
# Why this exists: Main's rule from Dec 6 is that a page which did not render is not zero
# comments. A sign-in wall, an empty shell, a spinner or a bot check all look like "nothing
# there" to a reader in a hurry, and the digest then reports a quiet inbox that was never read.
# So the page text goes through here, and "no comments" is only printed when the page actually
# showed its list or said there were none. Anything else prints UNREADABLE with the reason.
#
# Five states, because "nothing there" has five different meanings:
#   empty  the page said so in its own words ("No comments found", "No replies yet")
#   count  the page showed a number of comments
#   quiet  the page rendered and carried nothing to reply to, proven by the markers the caller
#          passed with --rendered. X's notifications page has no "no notifications" line: it
#          renders a timeline that happens to hold one unrelated item, so a marker the caller
#          actually saw is the only honest evidence the page worked.
#   gone   the thing is not there any more (a removed video, a deleted post), which is a finding
#          about the account, not a quiet inbox
#   wall / unknown  unreadable
#
# Exit 0 when the platform was readable, 3 when it was not: a caller can refuse to write a zero.
import re, sys

WALL = (
    "you don't have permission", 'you do not have permission', 'oops, something went wrong',
    'access denied', 'too many requests', 'rate limit', 'verify you are human',
    'unusual traffic', 'sign in to continue', 'log in to continue', 'please sign in',
    'something went wrong', 'try again later', 'captcha',
)

# The page is not a wall: it answered, and it says the post or video is not there. That is worth
# its own line in the digest, because a video that has been taken down looks exactly like a page
# nobody checked.
GONE = (
    "couldn't find this page", 'could not find this page', 'page not available',
    "page isn't available", 'video currently unavailable', 'this video is unavailable',
    "content isn't available", 'this post is unavailable', 'post not found',
    'sorry, this page', 'video unavailable',
)

EMPTY = (
    'no comments yet', 'no comments found', 'no comments', 'be the first to comment',
    'no activity yet', 'nothing to see here', 'no new notifications', 'no notifications',
)

# Each platform says "nobody has replied" in its own words, and the digest should use that word:
# Threads and X have replies and mentions, not comments.
EMPTY_BY_PLATFORM = {
    'threads': ('no replies yet', 'no replies'),
    'x': ('no notifications yet', 'no new notifications'),
    'tiktok': ('no comments yet', 'be the first to comment'),
}
NOUN = {'threads': 'no replies', 'x': 'no replies or mentions'}

COUNT = re.compile(r'(\d[\d,]*)\s+(?:new\s+)?(?:unread\s+)?comments?\b', re.I)


def classify(text, platform=''):
    """('wall', marker) | ('gone', marker) | ('empty', None) | ('count', n) | ('unknown', None).

    A wall is checked first: a page can carry the word "comments" in its own error text, and
    reading that as a count is how a broken page becomes a number.
    """
    t = (text or '').lower()
    for m in WALL:
        if m in t:
            return ('wall', m)
    for m in GONE:
        if m in t:
            return ('gone', m)
    for m in EMPTY_BY_PLATFORM.get(platform, ()) + EMPTY:
        if m in t:
            return ('empty', None)
    hit = COUNT.search(text or '')
    if hit:
        n = int(hit.group(1).replace(',', ''))
        return ('count', n)
    return ('unknown', None)


def line(platform, state, n=None):
    """The digest line, and never a zero the page did not show."""
    noun = NOUN.get(platform, 'no comments')
    if state == 'wall':
        return '%s: UNREADABLE (%s on the page)' % (platform, n)
    if state == 'gone':
        return '%s: UNREADABLE (the page is gone: %s)' % (platform, n)
    if state == 'empty':
        return '%s: checked, %s' % (platform, noun)
    if state == 'quiet':
        return '%s: checked, %s (the page rendered)' % (platform, noun)
    if state == 'count':
        return '%s: checked, %s on screen' % (platform, n)
    return '%s: UNREADABLE (page showed neither a comment list nor a zero)' % platform


def main(argv):
    platform, path, rendered = 'platform', None, []
    i = 1
    while i < len(argv):
        if argv[i] == '--platform' and i + 1 < len(argv):
            platform = argv[i + 1]; i += 2; continue
        if argv[i] == '--file' and i + 1 < len(argv):
            path = argv[i + 1]; i += 2; continue
        if argv[i] == '--rendered' and i + 1 < len(argv):
            rendered.append(argv[i + 1]); i += 2; continue
        i += 1
    text = open(path, encoding='utf-8', errors='ignore').read() if path else sys.stdin.read()
    state, extra = classify(text, platform)
    # A marker the caller passed is evidence the page rendered; it is only used when the page
    # itself said nothing about comments, and it has to be there or the line stays UNREADABLE.
    if state == 'unknown' and rendered and all(m.lower() in text.lower() for m in rendered):
        state = 'quiet'
    print(line(platform, state, extra))
    return 0 if state in ('empty', 'count', 'quiet') else 3


if __name__ == '__main__':
    sys.exit(main(sys.argv))
