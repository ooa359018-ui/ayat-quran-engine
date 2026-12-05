# The long slot's automatic fallback: repack smaller and re-certify, so a failed upload costs a
# repack instead of the noon slot.
#
#   python3 ship_long.py --day 2026-12-12 --why "upload stalled"
#
# Main, Dec 5: "give the long the same fallback the noon long has: if the browser upload of a
# 20 MB pack fails, stalls, or cannot be verified public with the right title and duration,
# repack lower and ship that rather than losing the slot. Report which one actually went."
#
# This is the repack-and-re-certify half. The upload and its verification are browser work and
# stay with whoever runs the slot; what this guarantees is that the smaller file exists, measures
# what it claims, and is READY on the board before anyone tries to send it. It prints the file to
# upload and the bitrate that went, so the digest can say which one shipped.
#
# One pass per call: the pack is sliced and resumable, so run it again until it prints READY.
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
FLOOR_MB = 8.0        # below this the fallback has nothing left to give; say so instead
SHRINK = 0.7          # each step keeps 70% of the size that just failed


def lower_target(current_mb):
    """The next smaller target: 70% of what failed, but never under the floor.

    Returns None when there is no useful step left, so a caller cannot quietly repack the same
    size and call it a fallback.
    """
    nxt = round(max(FLOOR_MB, current_mb * SHRINK), 1)
    if current_mb <= FLOOR_MB + 0.05:
        return None
    return nxt


def main(argv):
    # index 0 is the script name when called from a shell; a test may hand the flags alone
    args, i = {}, (0 if argv and argv[0].startswith('--') else 1)
    while i < len(argv):
        a = argv[i]
        if a.startswith('--') and i + 1 < len(argv):
            args[a[2:]] = argv[i + 1]; i += 2
        else:
            i += 1
    day = args.get('day')
    why = args.get('why') or 'upload failed'
    if not day:
        print('usage: ship_long.py --day YYYY-MM-DD [--why "what failed"]')
        return 2
    sys.path.insert(0, HERE)
    import prep
    media_dir, reason = prep.surah_dir(day)
    if not media_dir:
        print('ship_long: no media folder for %s: %s' % (day, reason))
        return 1
    master = os.path.join(media_dir, 'full', 'small.mp4')
    out = os.path.join(media_dir, 'full', 'upload.mp4')
    if not os.path.exists(master):
        print('ship_long: no master at %s, so there is nothing to repack' % master)
        return 1
    current_mb = os.path.getsize(out) / 1e6 if os.path.exists(out) else None
    if current_mb is None:
        print('ship_long: no packed file to step down from; run pack_chunked.py at a target first')
        return 1
    target = lower_target(current_mb)
    if target is None:
        print('ship_long: %.1f MB is already at the %.0f MB floor - no useful smaller pack; '
              'the slot needs a different file, not a repack' % (current_mb, FLOOR_MB))
        return 1
    print('ship_long: %s failed (%s). %.1f MB -> %.1f MB target' % (day, why, current_mb, target),
          flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, 'pack_chunked.py'), master, out,
                        '--target-mb', str(target)], capture_output=True, text=True)
    tail = ((r.stdout or '') + (r.stderr or '')).strip().splitlines()
    print('\n'.join(tail[-3:]), flush=True)
    if r.returncode != 0 or 'not finished' in (r.stdout or '').lower():
        print('ship_long: pack not finished - run this same command again to continue')
        return 3
    size_mb = os.path.getsize(out) / 1e6
    cert = subprocess.run([sys.executable, os.path.join(HERE, 'slot.py'), '--slot', '12:00',
                           '--day', day], capture_output=True, text=True)
    cout = (cert.stdout or '') + (cert.stderr or '')
    for line in cout.splitlines():
        if 'READY' in line or 'BLOCKED' in line or line.strip().startswith('-'):
            print('  ' + line.strip(), flush=True)
    if cert.returncode != 0:
        print('ship_long: the smaller pack is NOT certified - do not upload it; read the blockers')
        return 1
    print('ship_long: SHIP THIS %s  %.1f MB' % (out, size_mb))
    print('ship_long: re-upload it, then verify it is public with the right title and duration')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
