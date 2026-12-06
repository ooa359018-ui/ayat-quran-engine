# Turn a chapter-level recitation plus a timings file into the per-ayah shape the builder eats.
#
#   python3 aaqib_prepare.py --surah 112 --audio 112.mp3 --spans 112_ayahs.json \
#                            [--timings aaqib_112.json] [--out /downloads/ayat/surah112]
#
# build_surah.py wants, in its work dir, one NNN.wav per ayah (16 kHz mono) and a segments JSON in
# the quran-align shape. Aaqib Azeez gives us one MP3 per chapter, so this is the adapter: it cuts
# the chapter at the ayah spans and writes the files where the builder already looks. With no
# --timings it still cuts correctly from the spans alone, which is the ayah-level fallback.
import json, os, subprocess, sys

SR = 16000


def die(msg):
    print('aaqib_prepare: ' + msg)
    sys.exit(1)


def spans_from_timings(path, surah):
    data = json.load(open(path, encoding='utf-8'))
    out = {}
    for r in data:
        if r.get('surah') != surah:
            continue
        segs = r.get('segments') or []
        if not segs:
            continue
        out[r['ayah']] = (min(s[2] for s in segs) / 1000.0, max(s[3] for s in segs) / 1000.0)
    return out


def spans_from_file(path):
    d = json.load(open(path, encoding='utf-8'))
    return {a['ayah']: (a['start'], a['end']) for a in d['ayahs']}


def cut(audio, start, end, dest):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % start, '-to', '%.3f' % end,
                    '-i', audio, '-ac', '1', '-ar', str(SR), dest], check=True)


def dur(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default
    surah = int(opt('--surah', 112))
    audio = opt('--audio') or die('--audio is required')
    out = opt('--out') or os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'),
                                       'surah%d' % surah)
    if opt('--timings'):
        spans = spans_from_timings(opt('--timings'), surah)
    elif opt('--spans'):
        spans = spans_from_file(opt('--spans'))
    else:
        die('give --timings (word timings) or --spans (ayah spans from aaqib_align.py)')
    if not spans:
        die('no ayah spans for surah %d' % surah)
    os.makedirs(out, exist_ok=True)
    bad = 0
    for ayah in sorted(spans):
        st, en = spans[ayah]
        dest = os.path.join(out, '%03d.wav' % ayah)
        cut(audio, st, en, dest)
        got = dur(dest)
        want = en - st
        flag = '' if abs(got - want) <= 0.05 else '  MISMATCH'
        if flag:
            bad += 1
        print('  ayah %-3d %7.2f-%7.2f  wav %6.2fs  expected %6.2fs%s'
              % (ayah, st, en, got, want, flag))
    print('%d ayah file(s) in %s%s' % (len(spans), out,
                                       '' if not bad else '  (%d duration mismatch)' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
