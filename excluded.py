"""Ayah ranges no build may include, read from excluded_ranges.json (surah, first, last, why).

A build that quietly renders something different from what was asked is worse than one that
stops, so a range that overlaps an excluded ayah is refused loudly. Nothing is skipped or trimmed.
Add a future defect to the json file; no code changes. Remove its entry when the redo lands.
"""
import json, os, sys

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'excluded_ranges.json')


def refusal(surah, first, last, path=FILE):
    """The refusal text for a build range that overlaps an excluded ayah, else None."""
    try:
        rows = json.load(open(path))
    except FileNotFoundError:
        return None
    for r in rows:
        if int(r['surah']) == int(surah) and int(first) <= int(r['last']) and int(last) >= int(r['first']):
            a = r['first'] if r['first'] == r['last'] else '%s-%s' % (r['first'], r['last'])
            return ('REFUSED: surah %d ayah %s is excluded from every build, and the requested range '
                    '%d-%d includes it. Why: %s. Nothing was rendered; the range was not trimmed.'
                    % (int(surah), a, int(first), int(last), r['why']))
    return None


def guard(surah, first, last):
    msg = refusal(surah, first, last)
    if msg:
        print(msg, file=sys.stderr, flush=True)
        raise SystemExit(4)
