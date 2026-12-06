# Discover background candidates from Mixkit, the second free footage source.
#
#   python3 fetch_mixkit.py            # appends new candidates to pool_candidates.json
#   python3 vet.py --sheet --limit 24  # then look at them on the contact sheet
#
# Main, Dec 6: Coverr is nearly mined out (forty queries return nothing new), so the pool gets a
# second source with the same licence position: free for commercial use, no attribution, no
# watermark. The rule he set is the look, not the vendor, so Mixkit footage goes through exactly
# the same sheet, the same deny list and the same readability gate. What would change the look is
# people, buildings or a different treatment; those are rejected on the sheet like any other clip.
#
# The slug is mixkit-<category>-<id>: the id is what the CDN path needs, the category is there so a
# rejected clip is identifiable later. Mixkit slugs carry no descriptive words, so the token guard
# that catches "city" or "people" in a Coverr slug cannot see them: the sheet is the only check,
# which is why every Mixkit candidate has to be looked at before it reaches a video.
import json, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CAND = os.path.join(HERE, 'pool_candidates.json')
POOL = os.path.join(HERE, 'pool.json')
UA = {'User-Agent': 'Mozilla/5.0'}
# The same family as the Coverr queries: calm nature, water, weather, sky. Nothing urban, nothing
# indoors, nothing with a person doing something in it.
CATEGORIES = ['nature', 'sea', 'forest', 'mountains', 'sunset', 'snow', 'desert', 'waterfall',
              'clouds', 'river', 'lake', 'beach', 'sky', 'sunrise', 'fog',
              # added Dec 6 (second batch): the fifteen above are mined out, so ask for subjects
              # they never named. Same rule, and the sheet is still the only people/city check.
              'rain', 'night', 'stars', 'ice', 'cave', 'volcano', 'valley', 'grass', 'trees',
              'waves', 'coast', 'cliffs', 'underwater', 'island', 'flowers']


def page(cat):
    url = 'https://mixkit.co/free-stock-video/%s/' % cat
    try:
        html = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45) \
            .read().decode('utf-8', 'replace')
    except Exception as exc:
        print('skip %-12s %s' % (cat, exc))
        return []
    ids = re.findall(r'assets\.mixkit\.co/videos/(\d+)/\1-1080\.mp4', html)
    print('%-12s %d clip(s)' % (cat, len(set(ids))))
    return ['mixkit-%s-%s' % (cat, i) for i in sorted(set(ids))]


def main():
    from backgrounds import MANUAL_DENY, _banned, _denied
    have = set(json.load(open(POOL))['clips'])
    try:
        known = set(json.load(open(CAND))['candidates'])
    except (OSError, ValueError):
        known = set()
    found, seen_id = [], set()
    for cat in CATEGORIES:
        for slug in page(cat):
            # The same clip appears under several categories (a beach sunset is also "sunset"), and
            # the id is the clip. One id, one slug: two names for one video would let it be picked
            # twice and show the same footage in two videos.
            vid = slug.rsplit('-', 1)[-1]
            if vid in seen_id:
                continue
            seen_id.add(vid)
            found.append(slug)
    add = [s for s in dict.fromkeys(found)
           if s not in have and s not in known and s not in MANUAL_DENY
           and s not in _denied() and not _banned(s)]
    if add:
        json.dump({'found_at': __import__('datetime').date.today().isoformat(),
                   'candidates': sorted(known | set(add))}, open(CAND, 'w'), indent=1)
    print('%d new candidate(s); %d in the file - vet them with vet.py before adding any'
          % (len(add), len(known | set(add))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
