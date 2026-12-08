# What a slot must NOT post to, and why. One place, read by the board, the slot runner and status.
#
# Main, Dec 6: TikTok treats @ayat_tilawa_quran as an automated account, so browser uploads stopped
# for three days from 06:21, and what follows the pause is a probe (only the 10:00 short posts,
# 05:00 and 12:00 held, longs held until the recitation switches). The terms live in
# tiktok_pause.json. Before this module the terms were printed by prep and prep alone, and a slot
# that read only its file paths could post to a platform the owner had just taken away.
import datetime, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'tiktok_pause.json')


def _load():
    try:
        return json.load(open(FILE, encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _when(s):
    try:
        return datetime.datetime.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def _naive(dt):
    """Compare in local wall clock: the file stores local times, callers may pass aware ones."""
    if dt is None:
        return None
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def _fmt(s):
    return (s or '')[:16].replace('T', ' ')


def line(now=None):
    """The pause or probe terms as one line for the board, or None when there is no file."""
    d = _load()
    if d is None:
        return None if not os.path.exists(FILE) else \
            'tiktok pause file is unreadable: treat tiktok as paused until it is fixed'
    now = _naive(now) or datetime.datetime.now()
    until = d.get('until') or ''
    # An override is a named slot on a named day that Main has opened by hand. It never covers a
    # long, and it never widens: everything else in this file still holds.
    ov = d.get('override') or {}
    ovtxt = (' | OVERRIDE %s: %s (%s)' % (ov.get('date', ''), ov.get('what', ''), ov.get('scope', ''))
             if ov and ov.get('what') else '')
    end = _when(until)
    probe = d.get('probe') or {}
    slots = ', '.join(probe.get('slots') or [])
    held = ' and '.join(probe.get('held') or [])
    if end and now >= end:
        # Said per slot: "tiktok is back" and "the 10:00 short goes to tiktok" are not the same.
        if slots:
            out = ('tiktok PROBE since %s: only the %s short posts; %s stay off, and %s'
                   % (_fmt(until), slots, held or 'the other slots',
                      probe.get('why', 'no reason recorded')))
            rules = d.get('rules') or {}
            if rules.get('vary_template'):
                out += ' | vary the template: %s' % rules['vary_template']
            return out + ovtxt
        return ('tiktok pause ended %s: posting may resume' % _fmt(until)) + ovtxt
    out = 'tiktok PAUSED until %s: %s' % (_fmt(until), d.get('reason', 'no reason recorded'))
    if slots:
        out += (' | then a probe, not a return to normal: only the %s short posts, %s stay off'
                % (slots, held or 'the other slots'))
        rules = d.get('rules') or {}
        if rules.get('vary_template'):
            out += ' | and vary the template: %s' % rules['vary_template']
    return out + ovtxt


def held(kind, slot, when=None):
    """{platform: why} for platforms this slot must not post to at `when` (default now).

    `kind` is 'short' or 'long', `slot` is 'HH:MM'. An empty dict means post to everything.
    """
    d = _load()
    if d is None:
        return {} if not os.path.exists(FILE) else \
            {'tiktok': 'pause file unreadable: treat tiktok as paused until it is fixed'}
    when = _naive(when) or datetime.datetime.now()
    end = _when(d.get('until'))
    ov = d.get('override') or {}
    if (ov and kind != 'long' and slot in (ov.get('slots') or [])
            and when.date().isoformat() == (ov.get('date') or '')):
        return {}
    probe = d.get('probe') or {}
    if end and when < end:
        return {'tiktok': 'paused until %s' % _fmt(d.get('until'))}
    if kind == 'long' and d.get('longs'):
        return {'tiktok': 'no long videos to tiktok until the recitation source is switched'}
    if probe and slot not in (probe.get('slots') or []):
        return {'tiktok': 'probe: only the %s slot posts' % (', '.join(probe.get('slots') or []))}
    return {}
