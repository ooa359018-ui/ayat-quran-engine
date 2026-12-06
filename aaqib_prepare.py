# Turn a chapter-level recitation plus a timings file into the per-ayah shape the builder eats.
#
#   python3 aaqib_prepare.py --surah 112 --audio 112.mp3 --spans 112_ayahs.json \
#                            [--timings aaqib_112.json [--offsets aaqib_112_offsets.json]] \
#                            [--out /downloads/ayat/surah112]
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


def probe_duration(path):
    """The chapter's own length, for the last ayah when its offset carries no end."""
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True)
    try:
        return float((out.stdout or '').strip())
    except ValueError:
        die('cannot read the duration of %s' % path)


def offsets_from_timings(path, surah, offsets_path=None):
    """Where to cut the chapter. These come from the ayah offsets, never from the word segments:
    the segments are milliseconds from the start of each AYAH's audio, which is what build_surah
    reads, so treating them as chapter time cuts every ayah after the first in the wrong place.
    That mistake still produced a segments file that looked fine, which is why it is refused here
    rather than guessed."""
    import offsets as OFF
    src = offsets_path
    if not src:
        side = (path[:-5] + '_offsets.json') if path.endswith('.json') else (path + '_offsets.json')
        if os.path.exists(side):
            src = side
    if not src:
        src = path            # the timings file itself may carry them
    try:
        d = json.load(open(src, encoding='utf-8'))
        if isinstance(d, dict) and d.get('surah') and int(d['surah']) != surah:
            die('%s holds surah %s, not %d' % (src, d['surah'], surah))
        spans = OFF.read(src)
    except (ValueError, KeyError, OSError):
        die('no ayah offsets with this timings file. Its word segments are milliseconds from each '
            "ayah's own start, so they cannot say where to cut the chapter. Pass --offsets <file> "
            '(colab_align.py writes <out>_offsets.json beside the timings).')
    prev = -1.0
    for ayah in sorted(spans):
        st, en = spans[ayah]
        if en is not None and en <= st:
            die('ayah %d has an offset that ends before it starts (%.2f-%.2f)' % (ayah, st, en))
        if st < prev - 0.001:
            die('ayah %d starts at %.2f s, before the previous ayah ended at %.2f s'
                % (ayah, st, prev))
        prev = en if en is not None else st
    return spans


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
    # --with-basmala is a switch: opt() would read the next argument as its value and a trailing
    # flag would come back None, which is how the first attempt at this silently cut nothing.
    WITH_BAS = '--with-basmala' in argv
    surah = int(opt('--surah', 112))
    audio = opt('--audio') or die('--audio is required')
    out = opt('--out') or os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'),
                                       'surah%d' % surah)
    if opt('--timings'):
        spans = offsets_from_timings(opt('--timings'), surah, opt('--offsets'))
    elif opt('--spans'):
        spans = spans_from_file(opt('--spans'))
    else:
        die('give --timings (word timings) or --spans (ayah spans from aaqib_align.py)')
    if not spans:
        die('no ayah spans for surah %d' % surah)
    os.makedirs(out, exist_ok=True)
    bad = 0
    total = None
    for ayah in sorted(spans):
        if ayah == 0 and not WITH_BAS:
            # Off by default: the builder only reads an 000.wav when it is asked to show the
            # basmala as its own entry, and a file nobody reads is a trap for the next reader.
            continue
        st, en = spans[ayah]
        if en is None:
            if total is None:
                total = probe_duration(audio)
            en = total
        dest = os.path.join(out, '%03d.wav' % ayah)
        cut(audio, st, en, dest)
        got = dur(dest)
        want = en - st
        flag = '' if abs(got - want) <= 0.05 else '  MISMATCH'
        if flag:
            bad += 1
        print('  ayah %-3d %7.2f-%7.2f  wav %6.2fs  expected %6.2fs%s'
              % (ayah, st, en, got, want, flag))
    cut_n = len([a for a in spans if a != 0 or WITH_BAS])
    print('%d ayah file(s) in %s%s' % (cut_n, out,
                                       '' if not bad else '  (%d duration mismatch)' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
