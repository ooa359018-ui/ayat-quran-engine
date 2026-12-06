# Record what the in-page chunked upload actually did.
#
#   python3 transport_record.py --ok --bytes 61800000 --note "unlisted, 62 MB, one run"
#   python3 transport_record.py --fail --bytes 12000000 --note "the page dropped a slice at 12 MB"
#
# prep.py certifies a long over the 25 MB browser cap only when this record shows a successful
# upload at least as large as the file. The record is therefore load-bearing in both directions: a
# success written without a measured size would open the gate on nothing, and a note carrying a
# cookie, a session id or a token would put a credential in a file that gets read and quoted in
# reports. So the writer refuses a record with no size, and refuses a note that looks like a secret.
#
# The bytes are what the upload carried, not what the file is: a run that died at 12 MB is a 12 MB
# result, and recording the file's size instead would claim a proof that never happened.
import datetime, json, os, re, sys

D = os.environ.get('AYAT_DIR', '/downloads/ayat')
RESULT = os.path.join(D, 'transport_result.json')

# Words that should never appear in a note, and the shapes a credential takes when it is pasted.
SECRET_WORDS = ('password', 'passcode', 'pass phrase', 'cookie', 'token', 'bearer', 'secret',
                'api key', 'apikey', 'sessionid', 'session id', 'sid=', 'auth', 'otp', '2fa code')
LONG_BLOB = re.compile(r'[A-Za-z0-9+/=_-]{32,}')


def check(ok, nbytes, note):
    """Raise SystemExit with the reason when this record must not be written."""
    try:
        n = int(nbytes)
    except (TypeError, ValueError):
        raise SystemExit('transport_record: --bytes must be a whole number of bytes, got %r' % (nbytes,))
    if n <= 0:
        raise SystemExit('transport_record: --bytes must be a measured size above zero; a record with '
                         'no size proves nothing and would open the cap gate on nothing')
    note = (note or '').strip()
    low = note.lower()
    for w in SECRET_WORDS:
        if w in low:
            raise SystemExit('transport_record: the note looks like it carries a credential (%r); '
                             'describe the run, never paste a secret' % w)
    m = LONG_BLOB.search(note)
    if m:
        raise SystemExit('transport_record: the note carries a %d-character blob that looks like a '
                         'token; describe the run instead' % len(m.group(0)))
    if len(note) > 300:
        raise SystemExit('transport_record: the note is %d characters; keep it to one line under 300'
                         % len(note))
    return n, note, bool(ok)


def record(path=RESULT, ok=False, nbytes=0, note='', when=None):
    """Write the record. Returns the dict written. Refuses an unusable one."""
    n, note, ok = check(ok, nbytes, note)
    rec = {'ok': ok, 'bytes': n,
           'ts': when or datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
           'note': note}
    old = None
    if os.path.exists(path):
        try:
            with open(path, encoding='utf-8') as fh:
                old = json.load(fh)
        except Exception:
            old = None
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print('transport_record: wrote %s' % path)
    print('  %s  %.1f MB carried  %s' % ('PROVEN' if ok else 'FAILED', n / 1e6, rec['ts']))
    if old:
        print('  replaced: %s %.1f MB from %s'
              % ('PROVEN' if old.get('ok') else 'FAILED', int(old.get('bytes') or 0) / 1e6,
                 old.get('ts') or 'an unrecorded date'))
    return rec


def main(argv):
    def opt(k, d=None):
        return argv[argv.index(k) + 1] if k in argv and argv.index(k) + 1 < len(argv) else d
    if '--ok' not in argv and '--fail' not in argv:
        raise SystemExit('usage: transport_record.py (--ok | --fail) --bytes N [--note TEXT] [--path F]')
    if '--ok' in argv and '--fail' in argv:
        raise SystemExit('transport_record: pick one of --ok and --fail')
    record(path=opt('--path', RESULT), ok='--ok' in argv, nbytes=opt('--bytes'),
           note=opt('--note', ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
