# The batch: word timings for every chapter we are allowed to publish, one after another.
#
#   python3 aaqib_batch.py --plan              # print the list and stop; no audio, no GPU work
#   python3 aaqib_batch.py --run               # align every pending chapter
#   python3 aaqib_batch.py --run --limit 3     # first three only, to prove the loop
#   python3 aaqib_batch.py --run --only 36     # one chapter
#
# Why 92 and not 114: the recordings are not one licence. 92 chapters are CC0 1.0 and 21 are
# CC BY-SA 4.0, and the house rule puts BY-SA off rotation - a video built on share-alike audio
# may not be published the way these are. Aligning the 21 would be work that can never ship, and
# worse, it would leave timings on disk that look ready and are not. So the plan is the CC0 set,
# taken from the audio manifest's own licence field, never from a hand-written list.
#
# Resumable by construction: a chapter with an accepted cache entry is skipped, a chapter that
# fails is recorded as rejected and not retried in the same run, and the loop prints one line per
# chapter as it goes, so a dropped session costs only the chapter it was in the middle of.
import json, os, subprocess, sys, datetime, urllib.request

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
HERE = os.path.dirname(os.path.abspath(__file__))
MAN = os.path.join(D, 'aaqib', 'manifest.json')
CACHE = os.path.join(D, 'aaqib_cache', 'manifest.json')
OUT = os.path.join(D, 'aaqib', 'timings')
PROGRESS = os.path.join(D, 'aaqib', 'batch_progress.jsonl')
LICENCE_OK = ('CC0-1.0',)


def opt(k, d=None):
    a = sys.argv
    return a[a.index(k) + 1] if k in a else d


def load(p, default):
    if os.path.exists(p):
        return json.load(open(p, encoding='utf-8'))
    return default


def plan():
    """Every chapter we may publish, with its licence, and whether it already has timings."""
    man = load(MAN, {})
    if not man:
        raise SystemExit('aaqib_batch: no audio manifest at %s - run aaqib_audio.py --plan first' % MAN)
    cache = load(CACHE, {})
    rows, refused = [], []
    for key in sorted(man):
        e = man[key]
        lic = e.get('licence')
        if lic not in LICENCE_OK:
            refused.append((key, lic))
            continue
        state = (cache.get(key) or {}).get('status')
        rows.append({'surah': int(key), 'licence': lic, 'state': state or 'unaligned',
                     'audio': e.get('source_url') or e.get('path'), 'dur': e.get('duration')})
    return rows, refused


def pending(rows):
    return [r for r in rows if r['state'] != 'accepted']


def text_path(n):
    return os.path.join(D, 'text', '%03d_text.json' % n)


def local_audio(r):
    """The chapter's mp3 on this box. The gate measures the audio itself, so a URL is not enough:
    ffmpeg has to be able to read it, and the manifest already records where it came from."""
    e = load(MAN, {}).get('%03d' % r['surah'], {})
    path = e.get('path') or os.path.join(D, 'aaqib', '%03d.mp3' % r['surah'])
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        return path
    src = e.get('source_url')
    if not src:
        raise SystemExit('aaqib_batch: no source_url for %03d in the manifest' % r['surah'])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print('       %03d  fetching %s' % (r['surah'], src), flush=True)
    urllib.request.urlretrieve(src, path)
    return path


def run_one(r, idx, total):
    n = r['surah']
    os.makedirs(OUT, exist_ok=True)
    outp = os.path.join(OUT, 'aaqib_%03d.json' % n)
    asrp = os.path.join(OUT, 'aaqib_%03d_asr.json' % n)
    gate = os.path.join(OUT, 'gate_%03d.json' % n)
    t0 = datetime.datetime.now()
    print('[%d/%d] %03d  start  %s  %.0f s audio'
          % (idx, total, n, r['licence'], r['dur'] or 0), flush=True)
    audio = local_audio(r)
    cmd = [sys.executable, os.path.join(HERE, 'colab_align.py'), '--surah', str(n),
           '--audio', audio, '--text', text_path(n), '--out', outp, '--asr-out', asrp]
    p = subprocess.run(cmd, capture_output=True, text=True)
    tail = [l for l in (p.stdout or '').splitlines() if l.strip()][-3:]
    if p.returncode != 0 or not os.path.exists(outp):
        print('[%d/%d] %03d  ALIGN FAILED  %s' % (idx, total, n, (p.stderr or '').strip()[:200]),
              flush=True)
        subprocess.run([sys.executable, os.path.join(HERE, 'aaqib_cache.py'), '--set', '%03d' % n,
                        '--status', 'rejected'], capture_output=True)
        return False
    # The gate writes the report aaqib_cache reads, so the acceptance is on disk and not only in
    # the scrollback of a session that is about to disappear. --asr is passed on purpose: without
    # it the recogniser comparison is skipped and the file looks cleaner than it is.
    g = subprocess.run([sys.executable, os.path.join(HERE, 'aaqib_accept.py'),
                        '--timings', outp, '--audio', audio, '--text', text_path(n),
                        '--asr', asrp, '--report', gate],
                       capture_output=True, text=True)
    verdict = 'PASS' if g.returncode == 0 else 'FAIL'
    line = [l for l in (g.stdout or '').splitlines() if l.startswith(('ASR', 'JOINS'))]
    mins = (datetime.datetime.now() - t0).total_seconds() / 60.0
    print('[%d/%d] %03d  %s  %s  %.1f min' % (idx, total, n, verdict, ' | '.join(line)[:160], mins),
          flush=True)
    subprocess.run([sys.executable, os.path.join(HERE, 'aaqib_cache.py'), '--set', '%03d' % n,
                    '--status', 'accepted' if verdict == 'PASS' else 'rejected',
                    '--timings', outp, '--gate', gate], capture_output=True)
    with open(PROGRESS, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                            'surah': n, 'verdict': verdict, 'minutes': round(mins, 1),
                            'tail': tail}) + '\n')
    return verdict == 'PASS'


def main():
    rows, refused = plan()
    todo = pending(rows)
    if '--only' in sys.argv:
        want = int(opt('--only'))
        todo = [r for r in todo if r['surah'] == want]
    if '--limit' in sys.argv:
        todo = todo[:int(opt('--limit'))]
    print('plan: %d chapters may be published (%s); %d already accepted; %d to align now'
          % (len(rows), ', '.join(LICENCE_OK), len(rows) - len(pending(rows)), len(todo)))
    if refused:
        print('refused: %d chapter(s) not on a licence we publish, e.g. %s'
              % (len(refused), ', '.join('%s %s' % (k, v) for k, v in refused[:3])))
    if '--plan' in sys.argv or '--run' not in sys.argv:
        for r in todo:
            print('  %03d  %-9s  %s  %.0f s' % (r['surah'], r['licence'], r['state'], r['dur'] or 0))
        return 0
    ok = 0
    for i, r in enumerate(todo, 1):
        if run_one(r, i, len(todo)):
            ok += 1
    print('done: %d of %d passed the gate' % (ok, len(todo)))
    return 0 if ok == len(todo) else 1


if __name__ == '__main__':
    sys.exit(main())
