# Record a comment reply as a fact, so a digest can only claim the replies that happened.
#
#   python3 log_reply.py --platform youtube --url https://youtube.com/shorts/xxx --to @someone \
#                        --comment "ما شاء الله" --reply "بارك الله فيك"
#
# Why this exists (auditor, Dec 11): the standing rule is that simple dua, praise and thanks get a
# short warm Arabic reply, and the digest said replies were made while nothing on disk recorded one.
# A claim with no record is the kind of thing that reads as work until someone checks. Now every
# reply is a row in replies.jsonl, and digest_facts.py prints REPLIES from that file alone: no row,
# no claim.
#
# Two of the owner's rules are enforced here rather than remembered: a reply stays short, and it
# never carries a link. Anything that is not a simple dua, praise or thanks - a religious question,
# criticism, politics, a personal question, spam - is flagged to Main instead of answered, so this
# tool refuses to log a reply longer than a line.
import json, os, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'replies.jsonl')
MAX_CHARS = 300
PLATFORMS = ('youtube', 'x', 'instagram', 'threads', 'tiktok', 'pinterest', 'facebook')
LINKISH = ('http://', 'https://', 'www.', 't.co/', '.com', '.net', '.org')


def rows(path=None):
    path = path or LOG
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def main(argv):
    args, i = {}, 1
    while i < len(argv):
        if argv[i].startswith('--') and i + 1 < len(argv):
            args[argv[i][2:]] = argv[i + 1]; i += 2
        else:
            i += 1
    platform = (args.get('platform') or '').strip()
    url = (args.get('url') or '').strip()
    reply = (args.get('reply') or '').strip()
    comment = (args.get('comment') or '').strip()
    if platform not in PLATFORMS:
        print('refusing: --platform must be one of', ', '.join(PLATFORMS))
        return 2
    if not url:
        print('refusing to log a reply with no post url: a reply has to point at what it answered')
        return 2
    if not comment:
        print('refusing to log a reply with no comment text: say what was answered')
        return 2
    if not reply:
        print('refusing to log an empty reply')
        return 2
    if len(reply) > MAX_CHARS:
        print('refusing a %d-character reply: replies stay short (limit %d)' % (len(reply), MAX_CHARS))
        return 2
    low = reply.lower()
    if any(m in low for m in LINKISH):
        print('refusing a reply that carries a link: never share links in a comment reply')
        return 2
    at = args.get('at') or datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()
    rec = {'at': at, 'day': at[:10], 'platform': platform, 'url': url,
           'to': args.get('to') or '', 'comment': comment, 'reply': reply}
    if args.get('kind'):
        rec['kind'] = args['kind']
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps(rec, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
