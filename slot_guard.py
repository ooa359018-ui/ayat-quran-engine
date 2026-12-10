"""Refuse to build into a slot folder that another day already owns.

A slot folder is keyed by surah and tag (`surah56/s4`), not by date, so two days that use the same
surah share one folder. On Dec 10 that cost us: Friday's Al-Waqi'ah shorts were built into the same
five folders as tonight's, overwrote tonight's READY files, and only a hand-restore from /tmp put
them back. The fix is not a rule in a prompt - it is a refusal here, in the build, before a frame is
rendered.

`build.json` now records the day a build was for. A folder that holds a finished video for another
day is not this build's to overwrite; AYAT_OVERWRITE=1 says the overwrite is deliberate.
"""
import json, os


def other_day(folder, tag, day, out_name=None):
    """The day that owns this folder's finished video, or None when it is free to use.

    Unknown fails closed: a folder holding a video whose build.json is missing or says no day is
    not evidence that the video is ours to overwrite, and that was the hole the guard left open
    (audit, Dec 10). AYAT_OVERWRITE=1 is still the way to say the overwrite is deliberate.
    """
    out_name = out_name or ('short_%s.mp4' % tag)
    if not os.path.exists(os.path.join(folder, out_name)):
        return None
    try:
        was = json.load(open(os.path.join(folder, 'build.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return 'unknown (no build.json)'
    owner = was.get('day')
    if not owner:
        return 'unknown (build.json has no day)'
    if owner != day:
        return owner
    return None


def refuse(folder, tag, day, out_name=None):
    """Stop the build when it would overwrite another day's video."""
    owner = other_day(folder, tag, day, out_name)
    if owner and os.environ.get('AYAT_OVERWRITE') != '1':
        if owner.startswith('unknown'):
            raise SystemExit(
                'refused: %s already holds a video and its build.json does not say which day it '
                'was built for (%s). An unknown owner is not a free folder - the overwrite would '
                'destroy a file another day may still need. Name the day in build.json, or set '
                'AYAT_OVERWRITE=1 if the overwrite is deliberate.'
                % (os.path.join(folder, out_name or ('short_%s.mp4' % tag)), owner))
        raise SystemExit(
            'refused: %s already holds a video built for %s and this build is for %s. The folder '
            'is keyed by surah and slot, so writing here would destroy a file another day still '
            'needs. Build a different surah or tag, or set AYAT_OVERWRITE=1 if the overwrite is '
            'deliberate.' % (os.path.join(folder, out_name or ('short_%s.mp4' % tag)), owner, day))
    return True
