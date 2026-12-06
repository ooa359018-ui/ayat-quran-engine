# Where each ayah sits in the chapter, in seconds, whichever shape the converter wrote.
#
#   import offsets as OFF
#   offs = OFF.read('067_offsets.json', audio_dur=500.5)    # {ayah: (start, end or None)}
#
# Two converters write this file and they disagree twice: one nests the rows under "ayah_offsets"
# and the other under "offsets", and one writes seconds as start/end while the other writes
# offset_ms. Reading milliseconds as seconds puts every ayah a thousand times too far into the
# chapter, and the result still looks like a plausible file, so the unit is taken from the KEY and
# never from the size of the number. The end of the last ayah is the audio's own length when it is
# known, and None when it is not, so a caller that only needs the starts is never forced to invent
# one.
import json


def rows(path):
    d = json.load(open(path, encoding='utf-8'))
    if isinstance(d, list):
        return d
    if not isinstance(d, dict):
        raise ValueError('%s is not an offsets file' % path)
    return d.get('ayah_offsets') or d.get('offsets') or []


def read(path, audio_dur=None):
    r = rows(path)
    if not r:
        raise ValueError('%s carries no ayah offsets' % path)
    has_ms = [('offset_ms' in o) for o in r]
    if any(has_ms) and not all(has_ms):
        raise ValueError('%s mixes offset_ms and start; refusing to guess which one is right' % path)
    if all(has_ms):
        pairs = sorted((int(o['ayah']), float(o['offset_ms']) / 1000.0) for o in r)
        out = {}
        for i, (a, st) in enumerate(pairs):
            en = pairs[i + 1][1] if i + 1 < len(pairs) else audio_dur
            out[a] = (st, en)
        return out
    out = {}
    for o in r:
        if 'start' not in o:
            raise ValueError('%s has a row with neither offset_ms nor start: %r' % (path, o))
        out[int(o['ayah'])] = (float(o['start']), float(o['end']) if 'end' in o else None)
    return out
