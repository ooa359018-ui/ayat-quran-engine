# Move word starts that sit inside a measured silence to the end of that silence, and say so.
#
#   python3 aaqib_snap.py --timings w067_gate.json --audio 067.mp3 [--out snapped.json] [--max 1000]
#
# Why: the gate refuses a word that begins while the audio is quiet (aaqib_accept.py, the QUIET
# test). That refusal is right, but the fix belongs in one place instead of a hand edit. A start
# inside a silence is a start the aligner placed early; the silence ends where speech resumes, so
# that is where the word begins. Every move is printed with its old and new time, the count is
# printed, and a move longer than --max is refused rather than applied: past that it is not a snap,
# it is a different alignment wearing one.
#
# It never writes over its input. The snapped file goes through aaqib_accept.py like any other, and
# the gate's verdict on that file is the one that counts.
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aaqib_accept as A


def main(argv):
    def opt(k, d=None):
        return argv[argv.index(k) + 1] if k in argv else d
    tim, audio = opt('--timings'), opt('--audio')
    if not tim or not audio:
        print('aaqib_snap: need --timings and --audio')
        return 2
    mx = float(opt('--max', '1000')) / 1000.0
    out = opt('--out') or (tim[:-5] + '_snapped.json')
    if os.path.abspath(out) == os.path.abspath(tim):
        print('aaqib_snap: refusing to write over the input')
        return 2
    data = json.load(open(tim, encoding='utf-8'))
    offp = opt('--offsets') or (tim[:-5] + '_offsets.json')
    offs = {}
    if os.path.exists(offp):
        d = json.load(open(offp, encoding='utf-8'))
        rows = d.get('ayah_offsets') if isinstance(d, dict) else d
        offs = {int(o['ayah']): float(o['start']) for o in rows}
    rms = A.rms_frames(audio)
    sil = A.silence_runs(rms)
    moves, refused = [], []
    for r in data:
        a = r.get('ayah')
        o0 = offs.get(a, 0.0)
        for seg in r.get('segments') or []:
            st = seg[2] / 1000.0
            t = o0 + st                       # where this start really is in the chapter
            for s0, s1 in sil:
                # Only a real pause counts, the same 0.12 s minimum the gate uses. A word starting a
                # few frames before the RMS gate opens is the detector's edge, not a misplaced word,
                # and moving 51 of those would rewrite a file that was already right.
                if (s1 - s0) < A.MIN_PAUSE:
                    continue
                if s0 < t < s1 - 1e-6:
                    move = s1 - t
                    if move > mx:
                        refused.append((a, seg[0], round(t, 3), round(s1, 3), round(move, 3)))
                    else:
                        moves.append((a, seg[0], round(t, 3), round(s1, 3), round(move, 3)))
                        seg[2] = int(round((s1 - o0) * 1000))
                        if seg[3] <= seg[2]:
                            seg[3] = seg[2] + 20
                    break
    for m in moves:
        print('  moved ayah %d word %d: %.3f -> %.3f s (+%.0f ms)' % (m[0], m[1], m[2], m[3], m[4] * 1000))
    for m in refused:
        print('  REFUSED ayah %d word %d: %.3f -> %.3f s (+%.0f ms) is past --max' % (m[0], m[1], m[2], m[3], m[4] * 1000))
    if refused:
        print('aaqib_snap: %d move(s) refused, nothing written' % len(refused))
        return 1
    json.dump(data, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('aaqib_snap: %d word start(s) moved, wrote %s' % (len(moves), out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
