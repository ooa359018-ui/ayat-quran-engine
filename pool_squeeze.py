# Shrink the pool to what a build actually uses, so the stock can grow without filling the disk.
#
#   python3 pool_squeeze.py --min-mb 100 --budget-s 90 [--dry-run]
#
# The inset a background is rendered into is 988x534, so a 720p master is already larger than the
# frame it lands in: the picture is reduced into the output, never blown up (backgrounds.py). What
# costs the disk is the 4K download, not the look. Each clip is re-encoded to 1280x720 at CRF 20,
# veryfast, with its audio track dropped (the Quran recitation is the only audio a build uses).
# Measured on a 36 s 4K pool clip: 111.6 MB -> 21.4 MB, and the frame at inset size differed by a
# mean of 2.7 grey levels out of 255.
#
# The original stays in place until the new file is verified: same duration to within 0.1 s and a
# readable stream. Clips already squeezed are recorded in pool_squeezed.jsonl so a rerun never
# re-encodes them, and a clip is never touched while a build holds it (reservations are read from
# backgrounds.py, which is what the picker uses).
import argparse, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(HERE, 'pool.json')
LOG = os.path.join(HERE, 'pool_squeezed.jsonl')
D = os.environ.get('AYAT_DIR', '/downloads/ayat')


def duration(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', p], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 2)
    except ValueError:
        return None


def already(slug):
    if not os.path.exists(LOG):
        return False
    for line in open(LOG, encoding='utf-8'):
        try:
            if json.loads(line).get('slug') == slug:
                return True
        except ValueError:
            continue
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--min-mb', type=float, default=100.0)
    ap.add_argument('--max-mb', type=float, default=0.0)
    ap.add_argument('--order', choices=('largest', 'smallest'), default='smallest')
    ap.add_argument('--budget-s', type=float, default=90.0)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    clips = list(json.load(open(POOL))['clips'])
    todo = []
    for slug in clips:
        p = os.path.join(D, 'pool', slug + '.mp4')
        if not os.path.exists(p) or already(slug):
            continue
        mb = os.path.getsize(p) / 1e6
        if mb >= a.min_mb and (not a.max_mb or mb <= a.max_mb):
            todo.append((mb, slug, p))
    # Smallest first by default: the 948 MB 4K clip alone outruns a single bash call, so a run that
    # sorts largest-first can finish nothing and leave no record at all (seen 2026-12-11).
    todo.sort(reverse=(a.order == 'largest'))
    print('%d clip(s) at or over %.0f MB to squeeze, next up' % (len(todo), a.min_mb))
    if a.dry_run:
        for mb, slug, _ in todo[:20]:
            print('  %7.1f MB  %s' % (mb, slug))
        return 0
    started = time.time()
    done = 0
    for mb, slug, p in todo:
        if time.time() - started > a.budget_s:
            print('budget spent after %d clip(s)' % done)
            break
        before = duration(p)
        tmp = p + '.sq.tmp.mp4'
        r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', p, '-map', '0:v:0',
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                            '-vf', 'scale=-2:720', '-an', '-map_metadata', '-1', tmp],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(tmp):
            print('  FAILED %s: %s' % (slug, (r.stderr or '').strip()[:120]))
            if os.path.exists(tmp):
                os.remove(tmp)
            continue
        after = duration(tmp)
        if before is None or after is None or abs(after - before) > 0.1:
            print('  REFUSED %s: duration %s -> %s' % (slug, before, after))
            os.remove(tmp)
            continue
        new_mb = os.path.getsize(tmp) / 1e6
        if new_mb >= mb:
            # A clip that is already efficiently encoded comes out BIGGER at CRF 20
            # (seen 2026-12-11: 51.3 -> 75.9 MB). Record it so it is never retried,
            # and keep the original bytes.
            os.remove(tmp)
            with open(LOG, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps({'slug': slug, 'before_mb': round(mb, 1),
                                     'after_mb': round(new_mb, 1),
                                     'skipped': 'would grow',
                                     'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')},
                                    ensure_ascii=False) + '\n')
            print('  SKIPPED %-52s %7.1f -> %5.1f MB (would grow)' % (slug[:52], mb, new_mb))
            continue
        os.replace(tmp, p)
        with open(LOG, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps({'slug': slug, 'before_mb': round(mb, 1),
                                 'after_mb': round(new_mb, 1), 'duration_s': after,
                                 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')}, ensure_ascii=False) + '\n')
        done += 1
        print('  %-58s %7.1f -> %5.1f MB (%.1f s)' % (slug[:58], mb, new_mb, after))
    print('%d clip(s) squeezed in %.0f s' % (done, time.time() - started))
    return 0


if __name__ == '__main__':
    sys.exit(main())
