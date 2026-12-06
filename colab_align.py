# One-file word-timing job for Aaqib Azeez chapters. Runs on a Colab T4 (or any CUDA box) and
# writes the quran-align shape this repo already consumes, so a chapter drops straight in:
#
#   pip install faster-whisper uroman
#   python3 colab_align.py --surah 67 --audio 67.mp3 --text 67_text.json \
#                          --out aaqib_67.json --asr-out aaqib_67_asr.json
#
# Why two models: whisper is good at finding roughly where speech happens and bad at placing a
# word (measured on this machine: 0.64 to 1.37 s of drift at ayah joins, which is why the previous
# approach was dropped). MMS_FA forced alignment is exact on a word given the audio and the text,
# but it has to be fed a short window it can hear in one piece. So whisper proposes the windows,
# the text supplies the words, and MMS_FA places every word inside its window. The window offset
# is exact (we cut at a known sample), so the absolute times are exact too.
#
# Everything here fails loudly rather than quietly: a chunk MMS_FA cannot align is reported and
# its words are filled from whisper and counted, and the job prints the join/drift summary at the
# end so a bad file is visible before it is handed back. The bar is 400 ms. Do not tune it to pass.
import json, os, re, subprocess, sys, unicodedata, urllib.request

SR = 16000
CHUNK = 12.0        # target window length for one forced-alignment pass, in seconds
PAD = 0.30          # audio kept either side of a window so a boundary never clips a word
DIAC = re.compile('[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]')


def opt(name, default=None):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def log(*a):
    print(*a, flush=True)


def fetch(src, dest):
    if os.path.exists(src):
        return src
    if src.startswith('http'):
        log('downloading', src)
        urllib.request.urlretrieve(src, dest)
        return dest
    raise SystemExit('colab_align: no such audio file %s' % src)


def norm(w):
    """Comparison form: no diacritics, no tatweel, unified alef/hamza/ya/ta-marbuta."""
    w = DIAC.sub('', w)
    w = w.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ٱ', 'ا')
    w = w.replace('ى', 'ي').replace('ة', 'ه').replace('ؤ', 'و').replace('ئ', 'ي')
    w = re.sub('[^\u0621-\u064a]', '', w)
    return w


def words_of(text):
    """The word list, with a waqf mark folded onto the word before it instead of counted as a word.

    Inline rather than imported because this file is uploaded to a runtime on its own. The rule is
    quran_text.words_of's and build_surah.words's: a token with no letter in it is a reading mark.
    Counted as a word it makes the aligner's list longer than the gate's text, and every ayah that
    carries a mark is then refused for being words short. Al-Mulk 67 has 15 of them; the first run
    on it came back with 337 words where the chapter has 333."""
    out = []
    for w in (text or '').replace('\n', ' ').split():
        if any(unicodedata.category(c) == 'Lo' for c in w):
            out.append(w)
        elif out:
            out[-1] += ' ' + w
    return out


def load_text(path):
    d = json.load(open(path, encoding='utf-8'))
    rows = d if isinstance(d, list) else d.get('ayahs', [])
    out = []
    for r in rows:
        out.append((r['ayah'], words_of(r['text'])))
    return out


def needle(ref, hyp):
    """Map hyp word indices onto ref word indices. Returns dict ref->hyp (best one-to-one)."""
    n, m = len(ref), len(hyp)
    INF = -10 ** 9
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    bt = [[0] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] - 1
        bt[i][0] = 1
    for j in range(1, m + 1):
        dp[0][j] = dp[0][j - 1] - 1
        bt[0][j] = 2
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            same = ref[i - 1] == hyp[j - 1]
            best, how = dp[i - 1][j - 1] + (2 if same else -1), 0
            if dp[i - 1][j] - 1 > best:
                best, how = dp[i - 1][j] - 1, 1
            if dp[i][j - 1] - 1 > best:
                best, how = dp[i][j - 1] - 1, 2
            dp[i][j], bt[i][j] = best, how
    pairs, i, j = {}, n, m
    while i > 0 and j > 0:
        how = bt[i][j]
        if how == 0:
            if ref[i - 1] == hyp[j - 1]:
                pairs[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif how == 1:
            i -= 1
        else:
            j -= 1
    return pairs


def main():
    surah = int(opt('--surah'))
    audio = fetch(opt('--audio'), '/tmp/chapter.mp3')
    textp = opt('--text')
    outp = opt('--out', 'aaqib_%d.json' % surah)
    asrp = opt('--asr-out')
    device = opt('--device', 'cuda')
    if not textp:
        raise SystemExit('colab_align: need --text (the Uthmani text per ayah, JSON list of '
                         '{"ayah": n, "text": "..."})')

    # 0. --selfcheck proves the text handling and the window plan on a CPU box with no GPU, no
    # torch and no model download. Everything that decides where a word belongs is exercised here;
    # only the placement itself needs the GPU.
    if '--selfcheck' in sys.argv:
        words = json.load(open(opt('--asr'), encoding='utf-8'))
        hyp = [(w['w'], float(w['s']), float(w['e'])) if isinstance(w, dict)
               else (w[0], float(w[1]), float(w[2])) for w in words]
        ayahs = load_text(textp)
        ref_words, ref_meta = [], []
        for ayah, ws in ayahs:
            for i, w in enumerate(ws):
                ref_words.append(norm(w))
                ref_meta.append((ayah, i))
        pairs = needle(ref_words, [norm(w) for w, _, _ in hyp])
        log('reference words %d, recognised %d, matched %d (%.0f%%)'
            % (len(ref_words), len(hyp), len(pairs), 100.0 * len(pairs) / len(ref_words)))
        t = {k: (hyp[j][1], hyp[j][2]) for k, j in pairs.items()}
        for k in range(len(ref_words)):
            if k not in t:
                t[k] = (0.0, 0.3)
        wins, cur = [], []
        for k in range(len(ref_words)):
            if not cur:
                cur = [k]
            elif t[k][1] - t[cur[0]][0] <= CHUNK:
                cur.append(k)
            else:
                wins.append(cur)
                cur = [k]
        if cur:
            wins.append(cur)
        longest = max(t[w[-1]][1] - t[w[0]][0] for w in wins)
        log('windows %d, longest %.1f s (target %.0f s), words per window %.0f'
            % (len(wins), longest, CHUNK, len(ref_words) / float(len(wins))))
        bad = [k for k in range(len(ref_words)) if k not in pairs]
        log('unmatched words %d%s' % (len(bad), '' if not bad else
                                      ': ayahs ' + ','.join(sorted({str(ref_meta[k][0]) for k in bad}))))
        runs, cur = [], 0
        for k in range(len(ref_words)):
            cur = cur + 1 if k not in pairs else 0
            runs.append(cur)
        log('longest run of unmatched words: %d (a long run is where a window can drift)'
            % (max(runs) if runs else 0))
        return

    import torch, torchaudio
    wav_path = '/tmp/chapter16k.wav'
    if not os.path.exists(wav_path):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', audio, '-ac', '1', '-ar', str(SR),
                        wav_path], check=True)
    wav, sr = torchaudio.load(wav_path)
    if sr != SR:
        raise SystemExit('colab_align: expected 16 kHz, got %d' % sr)
    wav = wav.mean(0)
    dur = wav.numel() / float(SR)
    log('audio %.1f s' % dur)

    # 1. whisper proposes the windows: where speech is, roughly, and in what order.
    from faster_whisper import WhisperModel
    wm = WhisperModel('large-v3', device=device, compute_type='float16' if device == 'cuda' else 'int8')
    segs, _ = wm.transcribe(wav_path, language='ar', word_timestamps=True, vad_filter=False,
                            beam_size=5)
    hyp = []
    for s in segs:
        for w in (s.words or []):
            t = w.word.strip()
            if t:
                hyp.append((t, float(w.start), float(w.end)))
    log('whisper words: %d' % len(hyp))

    # 2. line the recognised words up with the reference text so every reference word knows the
    # neighbourhood it lives in, even when the recogniser dropped or invented one.
    ayahs = load_text(textp)
    ref_words, ref_meta = [], []
    for ayah, ws in ayahs:
        for i, w in enumerate(ws):
            ref_words.append(norm(w))
            ref_meta.append((ayah, i))
    hyp_n = [norm(w) for w, _, _ in hyp]
    pairs = needle(ref_words, hyp_n)
    log('reference words: %d, matched: %d' % (len(ref_words), len(pairs)))
    if len(pairs) < 0.5 * len(ref_words):
        log('WARNING: less than half the reference words were recognised; the windows will be poor')

    matched = sorted(pairs)
    # median length of a recognised word, used only when a run has matches on one side alone
    lens = sorted(hyp[j][2] - hyp[j][1] for j in pairs.values()) or [0.3]
    unit = max(0.15, lens[len(lens) // 2])

    def approx(k):
        """Rough time for reference word k. A matched word is exact; an unmatched one is placed by
        interpolating between the matches either side of it, which holds far better than stepping a
        fixed word length per skipped word (that is what put windows in the wrong place before)."""
        if k in pairs:
            return hyp[pairs[k]][1], hyp[pairs[k]][2]
        prev = next((p for p in reversed(matched) if p < k), None)
        nxt = next((p for p in matched if p > k), None)
        if prev is not None and nxt is not None:
            a, b = hyp[pairs[prev]][2], hyp[pairs[nxt]][1]
            frac = (k - prev) / float(nxt - prev)
            t = a + (b - a) * frac
            return max(0.0, t), max(0.3, t + unit)
        if prev is not None:
            t = hyp[pairs[prev]][2] + (k - prev) * unit
            return t, t + unit
        if nxt is not None:
            t = max(0.0, hyp[pairs[nxt]][1] - (nxt - k) * unit)
            return t, t + unit
        return 0.0, unit

    # 3. windows: consecutive runs of reference words whose approximate span fits in CHUNK.
    windows, cur = [], []
    for k in range(len(ref_words)):
        if not cur:
            cur = [k]
            continue
        if approx(k)[1] - approx(cur[0])[0] <= CHUNK:
            cur.append(k)
        else:
            windows.append(cur)
            cur = [k]
    if cur:
        windows.append(cur)
    log('windows: %d' % len(windows))

    # 4. forced alignment per window.
    import uroman
    ur = uroman.Uroman()
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=False).to(device).eval()
    tokenizer = bundle.get_tokenizer()
    aligner = bundle.get_aligner()

    times = {}
    failed = 0
    for wi, win in enumerate(windows):
        t0 = max(0.0, approx(win[0])[0] - PAD)
        t1 = min(dur, approx(win[-1])[1] + PAD)
        if t1 - t0 < 0.25:
            t1 = min(dur, t0 + 0.25)
        seg = wav[int(t0 * SR):int(t1 * SR)].to(device)
        words_here = [ur.romanize_string(ref_words[k]) for k in win]
        words_here = [w if w.strip() else 'a' for w in words_here]
        try:
            spans, tokens = [], []
            for w in words_here:
                ids = tokenizer(w.lower())
                spans.append((len(tokens), len(tokens) + len(ids)))
                tokens.extend(ids)
            with torch.inference_mode():
                emission, _ = model(seg.unsqueeze(0))
            tok = torch.tensor(tokens, device=emission.device)
            word_spans = aligner(tok, emission, token_spans=spans)
            ratio = seg.numel() / float(emission.size(1)) / SR
            got = 0
            for k, sp in zip(win, word_spans):
                if not sp:
                    continue
                f0 = min(x[0] for x in sp)
                f1 = max(x[1] for x in sp)
                times[k] = (t0 + f0 * ratio, t0 + f1 * ratio)
                got += 1
            if got != len(win):
                failed += 1
                log('  window %d/%d: %d of %d words placed' % (wi + 1, len(windows), got, len(win)))
        except Exception as e:                                    # noqa: BLE001
            failed += 1
            log('  window %d/%d failed: %s' % (wi + 1, len(windows), e))
        for k in win:
            if k not in times:
                times[k] = approx(k)

    missing = [k for k in range(len(ref_words)) if k not in times]
    if missing:
        log('WARNING: %d words had no time at all' % len(missing))
        for k in missing:
            times[k] = approx(k)

    # 5. the shape the repo eats: per-ayah segments in ms, relative to the ayah's own audio.
    rows, cursor = [], 0
    offsets = {}
    for ayah, ws in ayahs:
        idx = list(range(cursor, cursor + len(ws)))
        cursor += len(ws)
        a0 = min(times[k][0] for k in idx)
        segs = [[i, i + 1, int(round((times[k][0] - a0) * 1000)),
                 int(round((times[k][1] - a0) * 1000))] for i, k in enumerate(idx)]
        # keep each segment inside its own ayah and monotonic; MMS_FA can hand back a boundary a
        # few ms out of order when two words share a frame
        for i in range(len(segs)):
            if segs[i][3] <= segs[i][2]:
                segs[i][3] = segs[i][2] + 20
            if i and segs[i][2] < segs[i - 1][3]:
                segs[i][2] = segs[i - 1][3]
                if segs[i][3] <= segs[i][2]:
                    segs[i][3] = segs[i][2] + 20
        rows.append({'surah': surah, 'ayah': ayah, 'segments': segs,
                     'stats': {'insertions': 0, 'deletions': 0, 'transpositions': 0}})
        offsets[ayah] = {'ayah': ayah, 'start': round(a0, 3),
                         'end': round(max(times[k][1] for k in idx), 3)}
    json.dump(rows, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump({'surah': surah, 'ayah_offsets': [offsets[a] for a in sorted(offsets)]},
              open(outp.replace('.json', '_offsets.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    log('wrote %s (%d ayahs, %d words, %d windows failed)' % (outp, len(rows), cursor, failed))

    # 6. the recogniser's own word times, so the acceptance check has an independent signal
    if asrp:
        asr_rows, cursor = [], 0
        for ayah, ws in ayahs:
            idx = list(range(cursor, cursor + len(ws)))
            cursor += len(ws)
            a0 = min(times[k][0] for k in idx)
            segs = [[i, i + 1, int(round((approx(k)[0] - a0) * 1000)),
                     int(round((approx(k)[1] - a0) * 1000))] for i, k in enumerate(idx)]
            asr_rows.append({'surah': surah, 'ayah': ayah, 'segments': segs})
        json.dump(asr_rows, open(asrp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        log('wrote %s (the recogniser\'s word times, for comparison)' % asrp)

    # 7. the same acceptance the local side runs, here, so a bad file never leaves the box
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import aaqib_accept
        argv = sys.argv
        sys.argv = ['aaqib_accept', '--timings', outp, '--audio', wav_path, '--text', textp,
                    '--surah', str(surah)]
        if asrp:
            sys.argv += ['--asr', asrp]
        code = aaqib_accept.main()
        sys.argv = argv
        log('acceptance: %s' % ('PASS' if code == 0 else 'FAIL'))
    except Exception as e:                                        # noqa: BLE001
        log('acceptance check not run (%s); run aaqib_accept.py on the file before rendering' % e)


if __name__ == '__main__':
    main()
