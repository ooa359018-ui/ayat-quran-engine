# One command a slot run can trust before it uploads anything.
#   python3 preflight.py FILE --kind short|long [--platform youtube] [--title 'سورة X 1-4']
#                                     [--audio PATH]
# Runs, in order: the platform/aspect check, the audio measurement, the readability gate, and the
# duplicate-post check against posts.jsonl. Then prints the exact steps that follow the upload.
# Exit 0 = safe to upload. Anything else = do not upload, fix the file first.
import os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))

# A slot folder keeps the recitation next to the render (audio.wav). A render that is
# shorter than its own audio was cut off mid-write and is not a video, whatever its
# stream headers say; nothing catches it later because the file plays and ends early.
AUDIO_NAMES = ('audio.wav', 'audio.m4a', 'audio.mp3', 'audio.opus')
SHORTFALL_S = 0.5

# The TikTok upload page takes a file through the browser, and the browser route caps
# the upload well below TikTok's own limit. The noon long is uploaded as a second,
# smaller encode for exactly this reason; a 186 MB master fails at the upload dialog.
BROWSER_MB_CAP = {'tiktok': 25.0}


def clean_upload_copy(f, title):
    """The path to upload: a copy named after the post's own title, or the file itself.

    The TikTok upload page copies the file's name into the caption box, which is how
    "5-short_v1" ended up in front of an Arabic caption. A slug in the name gets a copy under
    /tmp/ayat-upload named from the title. Returns f unchanged when the name is already clean or
    there is no title to name a copy with, so callers can compare the two and only print when
    they differ.
    """
    stem = os.path.splitext(os.path.basename(f))[0]
    if not title or not re.search(r'[-_]', stem):
        return f
    safe = re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|]', ' ', title)).strip()
    dest = os.path.join('/tmp/ayat-upload', safe + os.path.splitext(f)[1])
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if not os.path.exists(dest) or os.path.getsize(dest) != os.path.getsize(f):
        shutil.copy2(f, dest)
    return dest


def shortfall(render_s, audio_s):
    """Seconds by which a render falls short of its audio, or 0 when it covers it."""
    try:
        return max(0.0, float(audio_s) - float(render_s))
    except (TypeError, ValueError):
        return 0.0


def probe_duration(f):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', f], capture_output=True, text=True)
    try:
        return float((r.stdout or '').strip())
    except ValueError:
        return None


def find_audio(f, given=None):
    if given:
        return given if os.path.exists(given) else None
    d = os.path.dirname(os.path.abspath(f))
    for n in AUDIO_NAMES:
        p = os.path.join(d, n)
        if os.path.exists(p):
            return p
    return None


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
    vid = [sys.executable, os.path.join(HERE, 'check_video.py'), f,
           '--platform', args['platform'], '--max-min', max_min, '--aspect', aspect]
    cap = BROWSER_MB_CAP.get(args['platform'])
    if cap:
        vid += ['--max-mb', str(cap)]
    if run('video', vid):
        bad.append('video check')
    audio = find_audio(f, args.get('audio'))
    if not audio:
        print('--- audio match\nno source audio next to the render (pass --audio PATH to check it)')
    else:
        rd, ad = probe_duration(f), probe_duration(audio)
        print('--- audio match\nrender %.2f s vs audio %s: %.2f s'
              % (rd or 0, os.path.basename(audio), ad or 0))
        if rd is None or ad is None:
            print('could not read one of the durations; check the file by hand')
            bad.append('audio match (unreadable duration)')
        elif shortfall(rd, ad) > SHORTFALL_S:
            print('render is %.2f s shorter than its audio: truncated, rebuild it'
                  % shortfall(rd, ad))
            bad.append('render shorter than its audio (truncated)')
    if run('readability', [sys.executable, os.path.join(HERE, 'check_readability.py'), f,
                           '20' if kind == 'short' else '30']):
        bad.append('readability gate')
    if run('duplicate', [sys.executable, os.path.join(HERE, 'log_post.py'), 'check',
                         '--platform', args['platform'], '--file', f]):
        bad.append('already posted on ' + args['platform'])
    # The uploaded file's own name is what TikTok drops into the caption box, so a slug in the
    # file name is exactly how "5-short_v1" reached a post. Ship a clean-named copy to upload.
    stem = os.path.splitext(os.path.basename(f))[0]
    slug = bool(re.search(r'[-_]', stem))
    clean = clean_upload_copy(f, args.get('title'))
    if clean == f and slug and not args.get('title'):
        bad.append('file name carries a slug and there is no --title to name a clean copy')
    elif clean != f:
        print('--- upload name')
        print('file name carries a slug; upload this copy instead: %s' % clean)
    if args.get('title'):
        if run('caption', [sys.executable, os.path.join(HERE, 'captions.py'), '--check', args['title']]):
            bad.append('caption check')
    print('--- next steps')
    print('upload %s, then:' % os.path.basename(clean))
    print('  python3 verify_post.py URL')
    print('  python3 log_post.py add --platform %s --url URL --file %s --kind %s --title "%s"'
          % (args['platform'], f, kind, args['title'] or ''))
    print('    add --caption-file CAPTION.txt to the same line: the caption is then re-checked')
    print('    against the live post by `log_post.py verify`, which catches a dropped title')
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
