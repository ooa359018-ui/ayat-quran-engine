# Check that every cut ayah file really is that ayah.
#
#   python3 aaqib_verify.py --dir /tmp/s67 --text 67_text.json [--min 0.6]
#
# The spans come from an estimate, so they are checked by content: each NNN.wav is transcribed on
# its own and its words are matched against the ayah text. A span that drifted into the next ayah,
# or clipped its first word, shows up as a low match ratio here instead of in a published video.
import json, os, sys
from aaqib_boundaries import norm, align


def main(argv):
    def opt(k, d=None):
        return argv[argv.index(k) + 1] if k in argv else d
    d = opt('--dir') or die('--dir is required')
    text = {a['ayah']: a['text'] for a in json.load(open(opt('--text'), encoding='utf-8'))}
    minimum = float(opt('--min', 0.6))
    from faster_whisper import WhisperModel
    m = WhisperModel(opt('--model', 'small'), device='cpu', compute_type='int8', cpu_threads=1)
    bad = []
    for f in sorted(os.listdir(d)):
        if not f.endswith('.wav'):
            continue
        ayah = int(f.split('.')[0])
        ref = [w for w in (norm(x) for x in text[ayah].split()) if w]
        segs, _ = m.transcribe(os.path.join(d, f), language='ar', beam_size=1,
                               condition_on_previous_text=False)
        hyp = [w for w in (norm(t) for x in segs for t in x.text.split()) if w]
        pairs = align(ref, hyp)
        score = len(pairs) / float(len(ref)) if ref else 0.0
        flag = '' if score >= minimum else '  LOW'
        print('  ayah %-3d match %.2f  (%d/%d words)%s' % (ayah, score, len(pairs), len(ref), flag))
        if flag:
            bad.append(ayah)
    print('%d ayah(s) below %.2f: %s' % (len(bad), minimum, bad if bad else 'none'))
    return 1 if bad else 0


def die(msg):
    print('aaqib_verify: ' + msg)
    sys.exit(2)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
