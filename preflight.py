# One command a slot run can trust before it uploads anything.
#   python3 preflight.py FILE --kind short|long [--platform youtube] [--title 'سورة X 1-4']
# Runs, in order: the platform/aspect check, the audio measurement, the readability gate, and the
# duplicate-post check against posts.jsonl. Then prints the exact steps that follow the upload.
# Exit 0 = safe to upload. Anything else = do not upload, fix the file first.
import os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(name, cmd):
    print('--- %s' % name)
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or '').strip()
    if out:
        print(out)
    if r.returncode != 0:
        err = (r.stderr or '').strip()
        if err:
            print(err[-800:])
    return r.returncode


def main(argv):
    args = {'kind': 'short', 'platform': 'youtube', 'title': None}
    pos, i = [], 1
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv):
            args[a[2:]] = argv[i + 1]; i += 2
        elif a.startswith('--'):
            i += 1
        else:
            pos.append(a); i += 1
    if not pos:
        print(__doc__); return 2
    f = pos[0]
    if not os.path.exists(f):
        print('MISSING %s' % f); return 1
    kind = args['kind']
    aspect = 'vertical' if kind == 'short' else 'landscape'
    max_min = '3' if kind == 'short' else '720'
    bad = []
    if run('video', [sys.executable, os.path.join(HERE, 'check_video.py'), f,
                     '--platform', args['platform'], '--max-min', max_min, '--aspect', aspect]):
        bad.append('video check')
    if run('readability', [sys.executable, os.path.join(HERE, 'check_readability.py'), f,
                           '20' if kind == 'short' else '30']):
        bad.append('readability gate')
    if run('duplicate', [sys.executable, os.path.join(HERE, 'log_post.py'), 'check',
                         '--platform', args['platform'], '--file', f]):
        bad.append('already posted on ' + args['platform'])
    # The uploaded file's own name is what TikTok drops into the caption box, so a slug in the
    # file name is exactly how "5-short_v1" reached a post. Ship a clean-named copy to upload.
    clean = f
    stem = os.path.splitext(os.path.basename(f))[0]
    if re.search(r'[-_]', stem):
        title = args.get('title')
        if not title:
            bad.append('file name carries a slug and there is no --title to name a clean copy')
        else:
            safe = re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|]', ' ', title)).strip()
            dest = os.path.join('/tmp/ayat-upload', safe + os.path.splitext(f)[1])
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if not os.path.exists(dest) or os.path.getsize(dest) != os.path.getsize(f):
                shutil.copy2(f, dest)
            clean = dest
            print('--- upload name')
            print('file name carries a slug; upload this copy instead: %s' % dest)
    if args.get('title'):
        if run('caption', [sys.executable, os.path.join(HERE, 'captions.py'), '--check', args['title']]):
            bad.append('caption check')
    print('--- next steps')
    print('upload %s, then:' % os.path.basename(clean))
    print('  python3 verify_post.py URL')
    print('  python3 log_post.py add --platform %s --url URL --file %s --kind %s --title "%s"'
          % (args['platform'], f, kind, args['title'] or ''))
    print('  caption, every platform with an RTL field (TikTok, X, Threads, Pinterest, YouTube):')
    print('    set it as ONE bulk value, never per keystroke, then read the field back and run:')
    print('    python3 captions.py --compare CAPTION_FILE "<field text>"')
    print('    it refuses a dropped line, reversed text and a repeated hashtag; then read the post itself back')
    print('  python3 status.py')
    if bad:
        print('NOT READY: ' + ', '.join(bad))
        return 1
    print('READY')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
