# Fresh real-footage backgrounds for the ayat engine.
# Target look (@abo.3aid): cinematic nature / architecture stock footage with a muted, moody grade.
# Rule (user, Dec 4): every video gets backgrounds that no earlier video used.
#
#   from backgrounds import make_background
#   ids = make_background('/path/out.mp4', duration_s, 'video-name')
#
# Clips come from pool.json (fetch them with fetch_pool.py). Every clip is used by at most
# one video; used clips are recorded in backgrounds_used.json.
#
# ONE background per video (owner, Dec 8 2026): the picture does not change, cut or switch at any
# point from the first frame to the last - not per ayah, not per section. One clip is picked and
# ping-ponged (forward then reverse) for the whole duration, so the loop seam lands on itself and
# nothing else ever enters the frame. make_background refuses more than one clip rather than
# leaving the rule to whoever calls it. The format is written down in FORMAT.md.
#
# Clips are only marked used after the background file exists and is non-empty, so a failed
# render no longer burns three clips. release(video_name) frees a build's clips on failure,
# and `python3 backgrounds.py --check` prints how many clips are still free.
import glob, hashlib, shutil, json, os, re, subprocess, datetime, tempfile, math

HERE = os.path.dirname(os.path.abspath(__file__))
REG = os.path.join(HERE, 'backgrounds_used.json')
POOL = os.path.join(HERE, 'pool.json')
# Every background that has appeared in a published video, one JSON line per video. This is
# the record the third format rule stands on (FORMAT.md): a background that has been
# published is retired for good, and a build proves it is not a repeat by hashing the clip it
# picked against every line here.
PUBLISHED = os.path.join(HERE, 'backgrounds_published.jsonl')
D = os.environ.get('AYAT_DIR', '/downloads/ayat')
from geom import W, H, RADIUS  # canvas size follows AYAT_ASPECT
GRADE = ("eq=brightness=-0.05:contrast=1.06:saturation=0.72,"
         "colorbalance=bs=0.10:gs=0.04,colortemperature=6300")

# The approved look is cinematic nature. A night city with lit windows reached a built short on
# Dec 5 before anyone saw it, so the vetting rule lives in code now: a clip whose slug carries one
# of these words is never offered, whatever is in pool.json. Matched on whole slug tokens, so
# 'sunlight' is not 'lights'.
BANNED_TOKENS = {
    'city', 'cities', 'urban', 'building', 'buildings', 'street', 'streets', 'town', 'skyline',
    'rooftop', 'rooftops', 'traffic', 'highway', 'neon', 'lights', 'windows', 'skyscraper',
    'skyscrapers', 'cars', 'crowd', 'people', 'person', 'village', 'house', 'houses', 'mosque',
    'church', 'temple', 'road', 'roads', 'bridge', 'tower', 'towers', 'cableway', 'guy', 'man',
    'men', 'woman', 'women', 'boat', 'boats',
    # The rest of the owner's deny list, added after a palm clip reached the full 67 background:
    # the guard was running at pick time and the word simply was not in it, which is the quiet
    # way a deny list fails. Every word here is one he named, not a taste call.
    'palm', 'palms', 'resort', 'resorts', 'promenade', 'promenades', 'crop', 'crops',
    # Found by a pick that got through on Dec 6: a slug that says settlement and a frame full
    # of houses and terraced fields. The guard knew village and house but not these.
    'settlement', 'settlements', 'hamlet', 'hamlets', 'terrace', 'terraces',
    # Main, Dec 6: a hull, a rod, a wake trail. The slug cannot see the picture, but when
    # the slug does name one of these there is no reason to spend a look on it.
    'boat', 'boats', 'yacht', 'yachts', 'ship', 'ships', 'sailing', 'sailboat',
    'fisherman', 'fishing', 'angler', 'pier', 'dock', 'harbor', 'harbour',
}

# Slugs whose names look innocent but whose footage is not the approved look. Each one was
# watched frame by frame and rejected: the token guard cannot see a cliff path full of walkers.
MANUAL_DENY = {
    'coverr-party-at-the-lake-590',               # a motorboat at the mooring and swimmers in the water, in frame throughout
    'coverr-a-tide-of-foamy-waves-4378',          # cliff path crowded with people, headland building
    'coverr-storm-in-vilnius-lithuania-5273',     # city skyline silhouette under the storm
    'coverr-cableway-and-forest-in-the-mountains-817',  # cable car, pylons and wires
    'coverr-cloud-timelapse-8383',                # silhouetted rooftops along the lower band
    'coverr-an-empty-desert-2948',                # metal viewing railing across the lower right, in frame throughout
    'coverr-a-lake-near-a-forest-6426',           # wire fence in the foreground, utility pole with wires, a shed at the lake edge
    'coverr-a-stream-in-the-glade-9228',          # wooden gate and fence posts across the foreground
    'coverr-forest-covered-in-snow-6321',          # electricity pylon standing among the trees
    'coverr-snow-covered-forest-in-tierra-del-fuego-argentina-1704',  # a road crosses the aerial shot
    'coverr-calm-waves-in-an-ocean-gulf-4513',    # parked cars and a small building on the plateau above the cliff
    'coverr-foggy-mountains-in-fanal-madeira-island-5183',  # dirt road winding through the ridge, pylon on the left
    'coverr-foggy-mountains-in-sao-vicente-portugal-4171',  # thin cable line across the upper left of the ridge
    'coverr-desert-in-california-329',  # rejected on a contact sheet 2026-12-05
    'coverr-desert-view-2798',  # rejected on a contact sheet 2026-12-05
    'coverr-evening-by-the-lake-6142',  # rejected on a contact sheet 2026-12-05
    'coverr-exploring-nature-7214',  # rejected on a contact sheet 2026-12-05
    'coverr-hiding-from-the-rain-5467',  # rejected on a contact sheet 2026-12-05
    'coverr-lake-in-alentejo-portugal-1293',  # rejected on a contact sheet 2026-12-05
    'coverr-lake-in-queenstown-new-zealand-4722',  # rejected on a contact sheet 2026-12-05
    'coverr-large-waves-crashing-near-the-coast-5201',  # rejected on a contact sheet 2026-12-05
    'coverr-large-waves-crashing-on-the-rocky-shore-8765',  # rejected on a contact sheet 2026-12-05
    'coverr-lush-green-mountain-pathway',  # rejected on a contact sheet 2026-12-05
    'coverr-mountains-covered-with-fog-1363',  # rejected on a contact sheet 2026-12-05
    'coverr-mountains-in-lake-tekapo-new-zealand-5006',  # rejected on a contact sheet 2026-12-05
    'coverr-mountains-in-the-mist-in-salta-argentina-4770',  # rejected on a contact sheet 2026-12-05
    'coverr-nose-of-a-canoe-sailing-on-the-river-2740',  # rejected on a contact sheet 2026-12-05
    'coverr-panoramic-view-of-serene-beach-landscape',  # rejected on a contact sheet 2026-12-05
    'coverr-pine-trees-on-a-mountainside-5839',  # rejected on a contact sheet 2026-12-05
    'coverr-putting-snow-down-someone-s-shirt-4380',  # rejected on a contact sheet 2026-12-05
    'coverr-resort-in-a-pine-tree-forest-4481',  # rejected on a contact sheet 2026-12-05
    'coverr-river-viewed-through-a-square-grid-6554',  # rejected on a contact sheet 2026-12-05
    'coverr-rv-near-the-lake-1310',  # rejected on a contact sheet 2026-12-05
    'coverr-sandboarding-in-desert-7186',  # rejected on a contact sheet 2026-12-05
    'coverr-shack-above-the-river-379',  # rejected on a contact sheet 2026-12-05
    'coverr-silhouette-near-a-waterfall-3774',  # rejected on a contact sheet 2026-12-05
    'coverr-sitting-on-a-rock-near-the-waterfall-9524',  # rejected on a contact sheet 2026-12-05
    'coverr-slow-motion-waterfall-7808',  # rejected on a contact sheet 2026-12-05
    'coverr-snow-covering-a-fence-3875',  # rejected on a contact sheet 2026-12-05
    'coverr-snowball-fighting-in-the-forest-7136',  # rejected on a contact sheet 2026-12-05
    'coverr-stormy-sea-waves-crashing-on-pier',  # rejected on a contact sheet 2026-12-05
    'coverr-sunset-by-the-lake-421',  # rejected on a contact sheet 2026-12-05
    'coverr-surfer-near-a-desert-island-8912',  # rejected on a contact sheet 2026-12-05
    'coverr-taking-photos-in-the-forest-5717',  # rejected on a contact sheet 2026-12-05
    'coverr-the-lake-on-a-sunny-day-3051',  # rejected on a contact sheet 2026-12-05
    'coverr-thinking-on-a-mountain-top-152',  # rejected on a contact sheet 2026-12-05
    'coverr-throwing-a-snowball-at-the-camera-7145',  # rejected on a contact sheet 2026-12-05
    'coverr-timelapse-of-the-clouds-8020',  # rejected on a contact sheet 2026-12-05
    'coverr-travelers-in-the-desert-3525',  # rejected on a contact sheet 2026-12-05
    'coverr-tree-in-the-mist-4598',  # rejected on a contact sheet 2026-12-05
    'coverr-trees-covered-in-snow-6963',  # rejected on a contact sheet 2026-12-05
    'coverr-valley-in-the-mountains-in-salta-argentina-6806',  # rejected on a contact sheet 2026-12-05
    'coverr-view-of-the-lake-9592',  # rejected on a contact sheet 2026-12-05
    'coverr-waterfall-animation-4656',  # rejected on a contact sheet 2026-12-05
    'coverr-waterfall-in-tierra-del-fuego-argentina-2100',  # rejected on a contact sheet 2026-12-05
    'coverr-winter-forest-in-tierra-del-fuego-argentina-8132',  # rejected on a contact sheet 2026-12-05
    'coverr-a-hill-over-the-clouds-7754',  # rejected on a contact sheet 2026-12-05
    'coverr-a-majestic-rock-on-a-beach-9068',  # rejected on a contact sheet 2026-12-05
    'coverr-a-rocky-beach-6294',  # rejected on a contact sheet 2026-12-05
    'coverr-a-tropical-beach-681',  # rejected on a contact sheet 2026-12-05
    'coverr-beautiful-mountains-6520',  # rejected on a contact sheet 2026-12-05
    'coverr-christmas-trees-at-the-fair-9365',  # rejected on a contact sheet 2026-12-05
    'coverr-cliffs-in-portugal-717',  # rejected on a contact sheet 2026-12-05
    'coverr-coastguard-life-saving-ring-by-the-river-thames-london-7636',  # rejected on a contact sheet 2026-12-05
    'coverr-ducks-in-the-lake-8476',  # rejected on a contact sheet 2026-12-05
    'coverr-horses-in-a-rainforest-5725',  # rejected on a contact sheet 2026-12-05
    'coverr-inspecting-branches-of-a-tree-4276',  # rejected on a contact sheet 2026-12-05
    'coverr-island-in-the-sea-5236',  # rejected on a contact sheet 2026-12-05
    'coverr-looking-at-a-field-through-binoculars-6577',  # rejected on a contact sheet 2026-12-05
    'coverr-mountain-tops-9327',  # rejected on a contact sheet 2026-12-05
    'coverr-mountains-in-tierra-del-fuego-argentina-8442',  # rejected on a contact sheet 2026-12-05
    'coverr-mountains-near-the-sea-6401',  # rejected on a contact sheet 2026-12-05
    'coverr-peaceful-mindfulness-in-nature',  # rejected on a contact sheet 2026-12-05
    'coverr-red-rocks-in-salta-argentina-4265',  # rejected on a contact sheet 2026-12-05
    'coverr-relaxing-tropical-beach-5075',  # rejected on a contact sheet 2026-12-05
    'coverr-rocky-mountains-1692',  # rejected on a contact sheet 2026-12-05
    'coverr-running-through-a-grass-field-8369',  # rejected on a contact sheet 2026-12-05
    'coverr-sailing-on-a-lake-5926',  # rejected on a contact sheet 2026-12-05
    'coverr-selecting-a-christmas-tree-7216',  # rejected on a contact sheet 2026-12-05
    'coverr-sitting-on-the-mountain-top-1515',  # rejected on a contact sheet 2026-12-05
    'coverr-skating-near-the-mountains-3158',  # rejected on a contact sheet 2026-12-05
    'coverr-sun-reflecting-on-the-seawater-8165',  # rejected on a contact sheet 2026-12-05
    'coverr-a-field-above-the-clouds-2256',  # rejected on a contact sheet 2026-12-06
    'coverr-a-motorcyclist-taking-photos-of-nearby-pine-trees-9788',  # rejected on a contact sheet 2026-12-06
    'coverr-a-settlement-in-the-mountains-5585',  # rejected on a contact sheet 2026-12-06
    'coverr-a-trail-in-the-mountains-8373',  # rejected on a contact sheet 2026-12-06
    'coverr-climbing-on-the-rocks-3243',  # rejected on a contact sheet 2026-12-06
    'coverr-examining-a-tree-6207',  # rejected on a contact sheet 2026-12-06
    'coverr-fishing-in-a-lake-in-new-zealand-1358',  # rejected on a contact sheet 2026-12-06
    'coverr-green-cabbage-field-near-the-forest-2770',  # rejected on a contact sheet 2026-12-06
    'coverr-igloo-tents-near-the-mountains-7765',  # rejected on a contact sheet 2026-12-06
    'coverr-inspecting-a-tree-3701',  # rejected on a contact sheet 2026-12-06
    'coverr-misty-rocks-in-salta-argentina-9955',  # rejected on a contact sheet 2026-12-06
    'coverr-river-in-the-ger-s-national-park-8146',  # rejected on a contact sheet 2026-12-06
    'coverr-river-in-the-mountains-3803',  # rejected on a contact sheet 2026-12-06
    'coverr-running-down-a-hill-9842',  # rejected on a contact sheet 2026-12-06
    'coverr-running-up-a-hill-4927',  # rejected on a contact sheet 2026-12-06
    'coverr-savasana-by-the-sea',  # rejected on a contact sheet 2026-12-06
    'coverr-seaside-meditation-for-serenity',  # rejected on a contact sheet 2026-12-06
    'coverr-seaside-morning-run',  # rejected on a contact sheet 2026-12-06
    'coverr-seating-area-on-top-of-a-hill-6472',  # rejected on a contact sheet 2026-12-06
    'coverr-serene-beachside-sketching-session',  # rejected on a contact sheet 2026-12-06
    'coverr-serene-reading-time-by-the-seashore',  # rejected on a contact sheet 2026-12-06
    'coverr-slow-waves-9578',  # rejected on a contact sheet 2026-12-06
    'coverr-sunset-over-the-sea-7345',  # rejected on a contact sheet 2026-12-06
    'coverr-taking-photos-of-mountains-1732',  # rejected on a contact sheet 2026-12-06
    'coverr-taking-photos-of-the-mountains-6209',  # rejected on a contact sheet 2026-12-06
    'coverr-the-coast-next-to-mountains-in-sao-vicente-portugal-2357',  # rejected on a contact sheet 2026-12-06
    'coverr-trail-between-the-green-mountains-in-argentina-2955',  # rejected on a contact sheet 2026-12-06
    'coverr-trees-near-a-castle-8201',  # rejected on a contact sheet 2026-12-06
    'coverr-villas-by-the-sea-shore-5579',  # rejected on a contact sheet 2026-12-06
    'coverr-virtual-reality-in-nature',  # rejected on a contact sheet 2026-12-06
    'coverr-vr-experience-in-lush-forest',  # rejected on a contact sheet 2026-12-06
    'coverr-yachts-near-mountains-6947',  # rejected on a contact sheet 2026-12-06
    'coverr-a-beautiful-sunrise-in-lisbon-4121',  # rejected on a contact sheet 2026-12-06
    'coverr-a-train-surrounded-by-snow-enters-a-tunnel-5227',  # rejected on a contact sheet 2026-12-06
    'coverr-children-playing-at-salote-lake-5028',  # rejected on a contact sheet 2026-12-06
    'coverr-chilling-by-the-river-3632',  # rejected on a contact sheet 2026-12-06
    'coverr-cozy-beach-outing-on-a-cloudy-day',  # rejected on a contact sheet 2026-12-06
    'coverr-dnipro-river-view-7367',  # rejected on a contact sheet 2026-12-06
    'coverr-flags-waving-under-clear-blue-sky',  # rejected on a contact sheet 2026-12-06
    'coverr-forest-writing-retreat',  # rejected on a contact sheet 2026-12-06
    'coverr-futuristic-knight-in-snowy-tunnel',  # rejected on a contact sheet 2026-12-06
    'coverr-hanging-out-by-the-river-9359',  # rejected on a contact sheet 2026-12-06
    'coverr-heading-into-the-sea-2156',  # rejected on a contact sheet 2026-12-06
    'coverr-kids-playing-at-salote-lake-in-vilnius-2862',  # rejected on a contact sheet 2026-12-06
    'coverr-lake-tekapo-in-new-zealand-424',  # rejected on a contact sheet 2026-12-06
    'coverr-natures-desk-outdoor-writing-session',  # rejected on a contact sheet 2026-12-06
    'coverr-open-gate-covered-in-snow-7703',  # rejected on a contact sheet 2026-12-06
    'coverr-riding-the-waves-5758',  # rejected on a contact sheet 2026-12-06
    'coverr-sailing-down-the-river-4726',  # rejected on a contact sheet 2026-12-06
    'coverr-surfers-in-the-sea-7166',  # rejected on a contact sheet 2026-12-06
    'coverr-swans-at-salote-lake-in-vilnius-505',  # rejected on a contact sheet 2026-12-06
    'coverr-trees-blowing-in-the-wind-1487',  # rejected on a contact sheet 2026-12-06
    'mixkit-beach-1191',  # rejected on a contact sheet 2026-12-06
    'mixkit-beach-51500',  # rejected on a contact sheet 2026-12-06
    'mixkit-clouds-2168',  # rejected on a contact sheet 2026-12-06
    'mixkit-clouds-51105',  # rejected on a contact sheet 2026-12-06
    'mixkit-desert-52009',  # rejected on a contact sheet 2026-12-06
    'mixkit-fog-50943',  # rejected on a contact sheet 2026-12-06
    'mixkit-forest-1218',  # rejected on a contact sheet 2026-12-06
    'mixkit-forest-40657',  # rejected on a contact sheet 2026-12-06
    'mixkit-forest-41401',  # rejected on a contact sheet 2026-12-06
    'mixkit-forest-572',  # rejected on a contact sheet 2026-12-06
    'mixkit-lake-5002',  # rejected on a contact sheet 2026-12-06
    'mixkit-lake-5009',  # rejected on a contact sheet 2026-12-06
    'mixkit-mountains-4396',  # rejected on a contact sheet 2026-12-06
    'mixkit-mountains-51689',  # rejected on a contact sheet 2026-12-06
    'mixkit-mountains-51791',  # rejected on a contact sheet 2026-12-06
    'mixkit-nature-2213',  # rejected on a contact sheet 2026-12-06
    'mixkit-nature-4075',  # rejected on a contact sheet 2026-12-06
    'mixkit-nature-41576',  # rejected on a contact sheet 2026-12-06
    'mixkit-river-4682',  # rejected on a contact sheet 2026-12-06
    'mixkit-river-51600',  # rejected on a contact sheet 2026-12-06
    'mixkit-sea-1191',  # rejected on a contact sheet 2026-12-06
    'mixkit-sea-1197',  # rejected on a contact sheet 2026-12-06
    'mixkit-sea-1568',  # rejected on a contact sheet 2026-12-06
    'mixkit-sea-2168',  # rejected on a contact sheet 2026-12-06
    'mixkit-snow-3323',  # rejected on a contact sheet 2026-12-06
    'mixkit-sunrise-4831',  # rejected on a contact sheet 2026-12-06
    'mixkit-sunset-1191',  # rejected on a contact sheet 2026-12-06
    'mixkit-sunset-2168',  # rejected on a contact sheet 2026-12-06
    'coverr-birds-in-the-sky-219',  # rejected on a contact sheet 2026-12-06
    'coverr-childs-picnic-break-in-the-forest',  # rejected on a contact sheet 2026-12-06
    'coverr-ferris-wheel-and-the-blue-sky-1234',  # rejected on a contact sheet 2026-12-06
    'coverr-misty-mountains-in-salta-argentina-8076',  # rejected on a contact sheet 2026-12-06
    'coverr-paddle-ball-on-the-beach-4969',  # rejected on a contact sheet 2026-12-06
    'coverr-paddling-over-the-waves-9118',  # rejected on a contact sheet 2026-12-06
    'coverr-picking-up-a-stone-from-the-beach-917',  # rejected on a contact sheet 2026-12-06
    'coverr-playing-beach-paddleball-385',  # rejected on a contact sheet 2026-12-06
    'coverr-rusty-metal-by-the-beach-6651',  # rejected on a contact sheet 2026-12-06
    'coverr-solitude-in-nature-forest-picnic',  # rejected on a contact sheet 2026-12-06
    'coverr-spinning-on-the-beach-2672',  # rejected on a contact sheet 2026-12-06
    'coverr-surfer-zips-up-wetsuit-on-beach',  # rejected on a contact sheet 2026-12-06
    'coverr-the-vessel-sky-view-5546',  # rejected on a contact sheet 2026-12-06
    'coverr-united-states-flag-in-the-sky-1325',  # rejected on a contact sheet 2026-12-06
    'coverr-villas-by-the-sea-7295',  # rejected on a contact sheet 2026-12-06
    'mixkit-coast-44499',  # rejected on a contact sheet 2026-12-06
    'mixkit-coast-50273',  # rejected on a contact sheet 2026-12-06
    'mixkit-flowers-1168',  # rejected on a contact sheet 2026-12-06
    'mixkit-flowers-4881',  # rejected on a contact sheet 2026-12-06
    'mixkit-grass-1891',  # rejected on a contact sheet 2026-12-06
    'mixkit-island-38853',  # rejected on a contact sheet 2026-12-06
    'mixkit-night-40640',  # rejected on a contact sheet 2026-12-06
    'mixkit-night-41375',  # rejected on a contact sheet 2026-12-06
    'mixkit-rain-2846',  # rejected on a contact sheet 2026-12-06
    'pexels-11081181-high-trees-in-forest-in-winter',  # rejected on a contact sheet 2026-12-06
    'pexels-14164051-clouds-and-stars-on-night-sky',  # rejected on a contact sheet 2026-12-06
    'pexels-14374617-stars-on-night-sky',  # rejected on a contact sheet 2026-12-06
    'pexels-15637125-river-with-stone-totem-poles',  # rejected on a contact sheet 2026-12-06
    'pexels-18448945-a-black-and-white-photo-of-a-river-with-rocks',  # rejected on a contact sheet 2026-12-06
    'pexels-18762628-quad-bike-ride-desert-safari',  # rejected on a contact sheet 2026-12-06
    # (reached the Yasin long on Dec 5 and was swapped out before its slot; the railing is
    #  man-made and the look is nature only, which no slug token can see)
    'coverr-from-below-a-tree-4171',                           # readability gate on short-20-1-4
    'coverr-rain-falling-in-the-forest-9275',                  # readability gate on short-20-1-4
    'coverr-empty-glade-at-sunset-2574',                       # readability gate on short-20-1-4
    'coverr-palm-trees-at-twilight-8442',                      # palm trees are on the user's deny list (no palm trees); seen in the full67 background set at 0.6 s
    'coverr-waves-crashing-on-the-rocks-at-sea-160',          # a man standing on the rocks with a fishing rod, middle of frame, about 90 s of the Dec 8 long; seen by Main on the Dec 8 frame scan 2026-12-06
    'coverr-panning-shot-of-mountains-1958',                  # red-lit alpine peaks, the second strong colour in the Dec 8 set after the orange-red autumn leaves; Main refused the palette break 2026-12-06
    'coverr-waves-crashing-near-the-coast-4158',              # a vessel at upper left with a white wake trail fanning out behind it, in the Dec 7 long; Main brightened the frame and read it as a boat 2026-12-06
    'coverr-trees-covered-in-moss-7783',                      # two parked cars behind a wire fence, bottom left of the third frame; seen by Main on the cut55 pick sheet 2026-12-06
    'coverr-settlement-in-the-mountains-1676',                # houses and terraced fields across the valley floor, seen on the cut's own background plate at 10 and 40 s; the token guard knew village and house but not settlement
    'coverr-rain-on-a-red-flower-6463',                        # the only saturated colour in the set: hot red beside dark greens, greys and black water, reads as a stock photo dropped into a recitation; Main, Dec 6
    'coverr-rain-falling-on-windshield-6625',                  # raindrops on a car windshield: not nature, and blurred past use
    'coverr-sunrise-on-the-beach-9704',                        # a person walking the beach, boats on the water, two posts in frame
    'coverr-autumn-forest-9642',                               # a park avenue: post-and-rail fence, mown lawn, reads as a promenade
    'coverr-beautiful-trees-by-the-ocean-9884',                # aerial over a resort: white buildings, tracks and palms along the shore
    'coverr-mountain-top-trail-9791',                          # a stone-paved trail with steps: a built path, not untouched nature
    'coverr-rocky-river-8609',                                 # a paved stone channel, not a rocky river: built apron and cut blocks in frame
    'coverr-sunset-on-the-coastline-in-salta-argentina-8053',  # a building silhouette on the headland, the largest dark shape in frame
    'coverr-curious-squirrel-on-rocky-terrain',                # a cut-stone wall with wire netting behind the squirrel
    'mixkit-beach-2168',                                       # palms across the foreground of a sunset beach
    'coverr-a-child-looks-in-awe-at-the-luminous-cosmic-sky-above', # a person standing in a painted cosmic sky: not footage, and 4 s long
    'coverr-candolim-beach-7824',                              # people on the sand and a red beach structure top right
    'mixkit-island-2888',                                      # a resort island: thatched huts, a pier and umbrellas
    'pexels-20081119-sand-dune-fpv',  # rejected on a contact sheet 2026-12-07
    'pexels-20549731-over-the-lakes',  # rejected on a contact sheet 2026-12-07
    'pexels-20663724-two-winter-coniferous-trees-covered-in-snow',  # rejected on a contact sheet 2026-12-07
    'pexels-20663726-winter-coniferous-tree-covered-in-snow',  # rejected on a contact sheet 2026-12-07
    'pexels-26081684-aerial-view-of-a-snowy-mountain-valley-with-fog',  # rejected on a contact sheet 2026-12-07
    'pexels-27100098-the-sun-is-shining-through-the-trees-in-the-grass',  # rejected on a contact sheet 2026-12-07
    'pexels-27658737-a-view-of-the-mountains-from-above',  # rejected on a contact sheet 2026-12-07
    'pexels-27743078-a-snowy-path-in-the-woods-with-trees',  # rejected on a contact sheet 2026-12-07
    'pexels-27919158-big-bear-lake-boulder-cove-winter',  # rejected on a contact sheet 2026-12-07
    'pexels-28036565-green-foliage-being-hit-with-raindrops',  # rejected on a contact sheet 2026-12-07
    'pexels-28036568-colorful-leaves-with-rain-falling-in-the-background',  # rejected on a contact sheet 2026-12-07
    'pexels-28237492-a-stream-of-water-flowing-through-rocks-and-gravel',  # rejected on a contact sheet 2026-12-07
    'pexels-28499217-foggy-aerial-view-of-lush-green-hills',  # rejected on a contact sheet 2026-12-07
    'pexels-28651202-drone-view-of-snow-covered-forest',  # rejected on a contact sheet 2026-12-07
    'pexels-28927581-scenic-kolsai-lake-in-kazakhstan-with-mountains',  # rejected on a contact sheet 2026-12-07
    'pexels-29064708-foggy-forest-path-with-dense-atmosphere',  # rejected on a contact sheet 2026-12-07
    'pexels-29419147-misty-morning-over-lush-green-valley',  # rejected on a contact sheet 2026-12-07
    'mixkit-ice-5096',  # rejected on a contact sheet 2026-12-11
    'mixkit-underwater-4406',  # rejected on a contact sheet 2026-12-11
    'pexels-28570000-dynamic-ocean-waves-breaking-on-shore',  # rejected on a contact sheet 2026-12-11
    'pexels-39442243-majestic-mountain-range-overlooking-serene-lake',  # rejected on a contact sheet 2026-12-11
}


def _banned(slug):
    """Words in a clip slug that put it outside the approved look, if any."""
    return sorted(set(slug.lower().split('-')) & BANNED_TOKENS)


DENIED_FILE = os.path.join(os.environ.get('AYAT_DIR', '/downloads/ayat'), 'denied.json')


def denied_slugs():
    """Every clip a contact sheet has turned down: the inline set plus the durable file.

    MANUAL_DENY lives in this module, so a reject edits tracked code, and that edit is easy to
    lose: sync.py --force resets tracked files to origin. On Dec 6 a clip rejected at 10:33 came
    back on the next sheet at 10:36 for exactly that reason, its deny line never committed. The
    file below sits outside the repo next to the pool, so no reset can erase it.
    """
    out = set(MANUAL_DENY)
    try:
        out |= set(json.load(open(DENIED_FILE)).get('slugs') or [])
    except Exception:
        pass
    try:  # clips a build gate already refused: the same file the gate writes
        out |= {r['clip'] for r in json.load(open(os.path.join(
            os.environ.get('AYAT_DIR', '/downloads/ayat'), 'deny.json')))
            if isinstance(r, dict) and r.get('clip')}
    except Exception:
        pass
    return out


def deny_durable(slug):
    """Record a sheet rejection in the durable file. True when it was not already there.

    Not named deny(): that one already exists further down for gate failures, and shadowing it
    would break every caller that passes (clips, reason).
    """
    try:
        d = json.load(open(DENIED_FILE))
    except Exception:
        d = {'slugs': []}
    if slug in d['slugs']:
        return False
    d['slugs'].append(slug)
    json.dump(d, open(DENIED_FILE, 'w'), indent=1)
    return True


def _load():
    return json.load(open(REG)) if os.path.exists(REG) else {'used': []}


def _save(reg):
    json.dump(reg, open(REG, 'w'), indent=1)


def fingerprint(clip):
    """sha256 of the clip's own bytes: the identity a later build can prove itself against.

    The file name is not identity. A clip can be re-downloaded under another name, a renamed pool
    entry can carry the same footage, and a background already cut from it would then look new.
    The bytes are what actually appears on screen, so they are what gets hashed.
    """
    p = f'{D}/pool/{clip}.mp4'
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def published():
    """Every published background: the clip ids, their fingerprints and the videos they went in."""
    out = {'clips': set(), 'fingerprints': set(), 'videos': set()}
    if not os.path.exists(PUBLISHED):
        return out
    for line in open(PUBLISHED, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get('clip'):
            out['clips'].add(r['clip'])
        if r.get('fingerprint'):
            out['fingerprints'].add(r['fingerprint'])
        if r.get('video'):
            out['videos'].add(r['video'])
    return out


def assert_fresh(clips, video_name):
    """Refuse a background that has been published before. Raises; returns the fingerprints.

    The pool, the used registry and the build folders all say a clip is free until the video it
    went into actually ships. This is the check that stands after shipping: the clip ids and the
    bytes are both compared, so neither a renamed file nor a lost registry entry can bring a
    published background back.
    """
    pub = published()
    out = {}
    for c in clips:
        fp = fingerprint(c)
        if c in pub['clips']:
            raise RuntimeError('background %s already appeared in a published video (%s): the '
                               'format has no reuse, ever (FORMAT.md)'
                               % (c, ', '.join(sorted(pub['videos'])) or 'recorded'))
        if fp in pub['fingerprints']:
            raise RuntimeError('background %s is the same footage as a published background '
                               '(sha256 %s): the format has no reuse, ever (FORMAT.md)'
                               % (c, fp[:16]))
        out[c] = fp
    return out


def mark_published(video_name, clips=None, note=''):
    """Record that these backgrounds appeared in a published video. Append-only, one line per clip.

    Called when a post actually goes out (log_post.py), not when a build finishes: a render that
    never ships has not used its background, and retiring it early would spend the pool for
    nothing.
    """
    if clips is None:
        clips = _disk_used_for(video_name)
    rows = []
    for c in clips:
        try:
            fp = fingerprint(c)
        except FileNotFoundError:
            fp = ''
        rows.append({'ts': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                     'video': video_name, 'clip': c, 'fingerprint': fp, 'note': note})
    with open(PUBLISHED, 'a', encoding='utf-8') as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    return rows


def _disk_used_for(video_name):
    """The clips a build folder claims, from its base_ids.json."""
    for p in glob.glob(os.path.join(D, 'surah*', '*', 'base_ids.json')):
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        if d.get('name') == video_name or os.path.basename(os.path.dirname(p)) == video_name:
            return d.get('ids') or []
    return []


def _disk_used(root=None):
    """Every clip a build folder on disk claims, whether or not the registry knows the folder.

    reserve() records what it reserved and nothing else, so a folder built before it existed, or
    one whose entry was lost, leaves its clips looking free. On Dec 6 that handed الحديد a clip
    الرحمن's short was already using. The folders are the record; the registry is a convenience.
    """
    root = root or D
    out = set()
    for p in glob.glob(os.path.join(root, 'surah*', '*', 'base_ids.json')):
        try:
            out.update(json.load(open(p, encoding='utf-8'))['ids'])
        except Exception:
            continue
    return out


REFUSED = []  # (clip, reason) for every pool clip the look rule will not offer


def free_clips():
    used = {u['clip'] for u in _load()['used']} | _disk_used() | published()['clips']
    # denied_slugs(), not _denied(): the durable file is where deny_durable() puts a pick the gate
    # refused, and reading only deny.json meant the picker handed the same refused clip back on
    # every attempt - eight times in a row on the Dec 8 re-pick, then it gave up.
    denied = denied_slugs()
    out = []
    del REFUSED[:]
    for c in json.load(open(POOL))['clips']:
        if c in used:
            continue
        bad = _banned(c)
        if bad:
            REFUSED.append((c, 'slug word ' + ','.join(bad)))
        elif c in MANUAL_DENY:
            REFUSED.append((c, 'watched frame by frame and rejected'))
        elif c in denied:
            REFUSED.append((c, 'denied by a build gate or a sheet review'))
        else:
            out.append(c)
    return out


def _shipped_folders():
    """Build folders whose video has actually gone out, read from each post's own file path.

    posts.jsonl is the record of what shipped; the folder a post's file sits in (surah67/s5) is
    the build that produced it. A folder with no post behind it is a draft and still needs its
    clips, so it can never appear here.
    """
    out = set()
    p = os.path.join(HERE, 'posts.jsonl')
    if not os.path.exists(p):
        return out
    for line in open(p, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        m = re.search(r'/ayat/(surah[^/]+/[^/]+)/', (r.get('file') or '').replace('\\', '/'))
        if m:
            out.add(m.group(1))
    return out


def retired(root=None):
    """The clips a disk cleanup may remove, and nothing else.

    The first prune rule read backgrounds_published.jsonl alone. That file only starts on Dec 8,
    when mark_published landed, so it names 6 clips while the used registry already records 146
    across 54 videos - a prune driven by it would have called 140 burned clips free, and the next
    build could have picked footage that is already on screen in an earlier video.

    So the burned set is the registry plus the published record, and the clips kept back are the
    ones a build folder still claims where that folder's video has NOT shipped (a draft needs its
    background to be re-rendered). Everything else is safe: a shipped video is never re-rendered,
    the pool is re-downloadable by slug from pool.json, and the record of what went where stays in
    backgrounds_used.json and backgrounds_published.jsonl.
    """
    root = root or D
    burned = {u['clip'] for u in _load().get('used', [])} | published()['clips']
    shipped = _shipped_folders()
    keep = set()
    for p in glob.glob(os.path.join(root, 'surah*', '*', 'base_ids.json')):
        rel = os.path.relpath(os.path.dirname(p), root).replace(os.sep, '/')
        if rel in shipped:
            continue
        try:
            keep.update(json.load(open(p, encoding='utf-8')).get('ids') or [])
        except Exception:
            continue
    out = []
    for c in sorted(burned - keep):
        fp = os.path.join(root, 'pool', c + '.mp4')
        out.append({'clip': c, 'path': fp,
                    'bytes': os.path.getsize(fp) if os.path.exists(fp) else 0})
    return out


def refusal_report():
    """What the look rule refused, so a thin pool is a number in the build report and not a
    surprise when six clips come back looking like one forest."""
    return {'refused': len(REFUSED), 'free': None, 'clips': [{'clip': c, 'reason': r} for c, r in REFUSED]}


def _clip_durations():
    """Clip slug -> source seconds, cached on disk: probing 176 clips on every pick is 10 s of ffprobe."""
    try:
        got = json.load(open(DUR_CACHE))
        return got if isinstance(got, dict) else {}
    except Exception:
        return {}


def _log_slow_refusal(video_name, need, want, longest):
    try:
        with open(SLOW_LOG, 'a') as fh:
            fh.write(json.dumps({'ts': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                                 'video': video_name, 'need_s': round(need, 2),
                                 'want_s': round(want, 2), 'max_slow': MAX_SLOW,
                                 'longest_free': longest[1], 'longest_s': round(longest[0], 2)},
                                ensure_ascii=False) + '\n')
    except Exception as exc:
        print('  warning: could not write slow_refusals.jsonl: %s' % exc, flush=True)


def _only_long_enough(free, need_s, video_name, want_s):
    """Drop clips too short to carry `want_s` s under a MAX_SLOW stretch. Refuse if none is left."""
    if not need_s:
        return free
    durs = _clip_durations()
    dirty = False
    ok = []
    for c in free:
        d = durs.get(c)
        if d is None:
            d = _dur(os.path.join(D, 'pool', c + '.mp4')) or 0.0
            durs[c] = round(d, 3)
            dirty = True
        if d >= need_s:
            ok.append(c)
    if dirty:
        try:
            json.dump(durs, open(DUR_CACHE, 'w'), indent=0, sort_keys=True)
        except Exception:
            pass
    if not ok:
        longest = max(((durs.get(c, 0.0), c) for c in free), default=(0.0, ''))
        _log_slow_refusal(video_name, need_s, want_s, longest)
        raise RuntimeError(
            'no free clip long enough for %s: carrying %.1f s of background under a %.1fx slow needs '
            '%.1f s of source, and the longest free clip is %s at %.1f s. This is a pool shortage, not '
            'a stretch: grow the pool with python3 fetch_pool.py --discover, vet.py on the contact '
            'sheet, then pool.json.' % (video_name, want_s, MAX_SLOW, need_s, longest[1], longest[0]))
    # Longest first, then the same every-k-th spread so neighbouring videos still differ in scene.
    ok.sort(key=lambda c: -durs.get(c, 0.0))
    return ok


def pick(video_name, n, need_s=None, want_s=None):
    """Choose n unused clips. Does NOT record them: call commit() after a good render."""
    free = free_clips()
    if len(free) < n:
        # Not a shortage to paper over with a repeat: a background that has been published is
        # retired for good (FORMAT.md rule 3), so an empty shelf means new footage has to be found
        # and looked at, not that an old clip can come round again.
        raise RuntimeError(
            f'no never-published clip left for this video: {len(free)} free, need {n}. The '
            'format has no reuse, so the shelf has to be refilled: python3 fetch_pool.py '
            '--discover, then vet.py on the contact sheet, then add the kept clips to pool.json.')
    if REFUSED:
        print('  look rule refused %d unused clip(s); %d free' % (len(REFUSED), len(free)))
        for c, r in REFUSED[:15]:
            print('    refused %s: %s' % (c, r))
    # The warm-hour slugs are skipped before they are offered (Main, Dec 8): the longest portrait
    # clips skew to sunsets, and four in a row came back at 40-83% red and were refused by the
    # palette gate, which is time spent downloading and refusing rather than building. This only
    # reorders the queue; the gate still decides, and if the filter would leave too few clips the
    # unfiltered list is used instead.
    skip = ('sunset', 'sunrise', 'golden', 'dusk', 'dawn')
    cooler = [c for c in free if not any(t in c.lower() for t in skip)]
    if len(cooler) >= n:
        free = cooler
    # The slow ceiling comes after every existing filter, so a clip that fails the look rule is
    # never offered on the strength of its length (Main, Dec 9).
    free = _only_long_enough(free, need_s, video_name, want_s if want_s is not None else (need_s or 0) * MAX_SLOW)
    # deterministic but spread out: take every k-th unused clip so neighbours differ in scene
    step = max(1, len(free) // n)
    return [free[i * step] for i in range(n)]


def _refusal(clip):
    """The gate's own refusal for a clip, or None. Imported lazily: framecheck imports this module.

    A missing file is not a refusal here: the picker only needs to know whether a clip is denied,
    banned or a palette break, and a pool entry with no downloaded file yet is caught by the gate
    at build time with the path in the message.
    """
    try:
        import framecheck
        why = framecheck.refusal(clip)
    except Exception:
        return None
    return None if (why or '').startswith('no file at') else why


# Main, Dec 6, as a rule and not a one-off: "a long's set is wide establishing nature only. No
# macro, no close-up on a flat field, no frame where a large pale or bright area would sit under the
# text, and at most one warm clip per set. Cool and muted is the house look; the words are the
# colour." Two of those are measurable and enforced here; the other two are the human look.
BRIGHT_SHARE_LIMIT = 0.30     # this much of the frame above 0.82 luma is a pale field under white text
WARM_SHARE_LIMIT = 0.22       # this much warm, saturated colour is a warm clip
WARM_PER_SET = 1
GLARE_SHARE_LIMIT = 0.10      # this much near-white in the lower two thirds is a blown highlight


LOOK_CACHE = os.path.join(HERE, 'pool_looks.json')


def _look_cache_load():
    try:
        return json.load(open(LOOK_CACHE, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _look(clip):
    """(bright, warm, glare) shares for a clip, or (None, None, None) if unmeasurable.

    Cached by slug in pool_looks.json (Main, Dec 9 19:15: "compute each clip's look verdict once,
    store it by slug, and reuse it"). The look rule decodes a whole clip to keep one frame every
    three seconds, and it ran that same computation on the same unchanged file on every pick: a
    4K clip cost about 40 s of the one core each time, which is what stopped five short builds in
    their tracks on Dec 9. The verdict is now computed once and reused.

    The key carries the file's size and mtime, so a clip that is replaced - a downscale, a re-fetch
    - is measured again rather than trusted. Same guard, same frames, same answer, paid for once.
    A verdict that could not be measured is never cached, so a transient ffmpeg failure cannot
    freeze into a permanent None.
    """
    try:
        import framecheck
        st = os.stat(framecheck._clip_path(clip))
        size, mtime = st.st_size, int(st.st_mtime)
    except Exception:
        return None, None, None
    got = _look_cache_load().get(clip)
    if isinstance(got, dict) and got.get('size') == size and got.get('mtime') == mtime:
        return got.get('bright'), got.get('warm'), got.get('glare')
    try:
        bright, warm, glare = framecheck.look_stats(clip)
    except Exception:
        return None, None, None
    if bright is None:
        return bright, warm, glare
    cache = _look_cache_load()
    cache[clip] = {'bright': bright, 'warm': warm, 'glare': glare, 'size': size, 'mtime': mtime,
                   'at': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')}
    try:
        json.dump(cache, open(LOOK_CACHE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1,
                  sort_keys=True)
    except OSError:
        pass
    return bright, warm, glare


def reserve(video_name, n, need_s=None, want_s=None):
    """Pick n unused clips and record them at once, before anything renders.

    Recording used to wait for a good render (commit at the end of make_background), so a build
    that was killed held nothing: the next build for the following day read the same free list and
    picked the same six clips. That is how طه and الكهف ended up on one identical set on Dec 6,
    against the owner's rule that every video gets footage no earlier video used. A kill now
    leaves its clips reserved; release() is how a scrapped video gives them back.
    """
    # A reservation is per video, not per attempt. Re-picking on every attempt gave a killed
    # build a fresh set of clips each time, so the segment and piece caches (keyed by clip) never
    # hit, the background never finished, and every retry burned three more clips: five attempts
    # on one طه short spent fifteen. The clips already recorded for this video are its clips.
    reg = _load()
    mine = [u['clip'] for u in reg['used'] if u.get('video') == video_name]
    # A reservation can outlive the clip: a sheet review denies a clip after it was reserved, and a
    # sticky reservation then hands the same refused clip back on every attempt, so the gate refuses
    # forever and the video can never build. A clip that is now denied, banned or missing from the
    # pool stops being this video's clip, and a replacement is picked in its place.
    denied = _denied()
    pool_now = set(json.load(open(POOL))['clips'])
    # A reservation that has since shipped is dead too. The reservation is recorded before the
    # render and only retired when the post goes out, so a short that published while its own
    # build was being repaired kept the clip reserved: the rebuild picked the published clip
    # again, assert_fresh raised, and the slot had no way back (the 01:00 short on Dec 9). The
    # clip is published, not refused, so it is dropped here and a replacement is picked.
    pub = published()
    poisoned = [c for c in mine if c in MANUAL_DENY or c in denied or _banned(c)
                or c not in pool_now or c in pub['clips']]
    for c in mine:
        if c in poisoned:
            continue
        try:
            fp = fingerprint(c)
        except OSError:
            # An unreadable pool file is not proof that the footage shipped. Pool membership is
            # checked above, so a clip that is listed but unreadable is the gate's problem; this
            # branch used to poison it, and on Dec 10 that dropped every surviving clip of a
            # reservation (the selftest caught it) instead of keeping the rest of the set.
            continue
        if fp in pub['fingerprints']:
            poisoned.append(c)
    # The palette tripwire too. A replacement picked in a hurry tripped it (34% of a frame red),
    # and because the reservation was sticky the build looped between picking it and refusing it.
    for c in mine:
        if c in poisoned:
            continue
        why = _refusal(c)
        if why:
            print('  reservation drops %s: %s' % (c, why), flush=True)
            poisoned.append(c)
    if poisoned:
        print('  reservation dropped %d unusable clip(s): %s' % (len(poisoned), ', '.join(poisoned)),
              flush=True)
        reg['used'] = [u for u in reg['used'] if u['clip'] not in poisoned]
        _save(reg)
        mine = [c for c in mine if c not in poisoned]
    if len(mine) >= n:
        return mine[:n]
    # A fresh pick is checked before it is handed back, for the same reason a stale reservation is:
    # the gate refuses a palette break, and a clip that is picked, refused, and picked again is a
    # video that never builds. A refused pick is recorded as denied so no later pick sees it.
    need, got = n - len(mine), []
    warm = [c for c in mine if (_look(c)[1] or 0) > WARM_SHARE_LIMIT]
    tried = set(mine)
    for _ in range(8):
        try:
            batch = pick(video_name, need - len(got), need_s, want_s)
        except RuntimeError as exc:
            # The pool ran dry mid-pick. The message the picker raised is the useful one, so it is
            # re-raised with what this reservation managed to hold rather than swallowed.
            raise RuntimeError('%s (reserved %d of %d)' % (exc, len(got), need))
        for c in batch:
            if c in tried:
                continue
            tried.add(c)
            why = _refusal(c)
            if why:
                print('  pick refused %s: %s' % (c, why), flush=True)
                deny_durable(c)
                continue
            bright, w, glare = _look(c)
            if bright is not None and bright > BRIGHT_SHARE_LIMIT:
                # A pale, flat field is the worst thing to set white Amiri on, and that is a
                # property of the clip, not of the set, so it is refused for good.
                print('  pick refused %s: %.0f%% of the frame is a pale field under the text'
                      % (c, bright * 100), flush=True)
                deny_durable(c)
                continue
            if glare is not None and glare > GLARE_SHARE_LIMIT:
                # Main, Dec 6: "a large area near clipping white in the lower two thirds is a
                # refusal, same class as the pale field." Sun glare across water is the case.
                print('  pick refused %s: %.0f%% of the lower frame is blown white'
                      % (c, glare * 100), flush=True)
                deny_durable(c)
                continue
            if w is not None and w > WARM_SHARE_LIMIT:
                if len(warm) >= WARM_PER_SET:
                    print('  pick refused %s: %.0f%% warm, and the set already has %s'
                          % (c, w * 100, warm[0]), flush=True)
                    continue
                warm.append(c)
            got.append(c)
        if len(got) >= need:
            break
    if len(got) < need:
        raise RuntimeError('background pool has no %d usable clips left: %d of %d picked clean'
                           % (need, len(got), need))
    clips = mine + got
    commit(clips, video_name)
    return clips


def commit(clips, video_name):
    reg = _load()
    have = {u['clip'] for u in reg['used']}
    for c in clips:
        if c not in have:
            reg['used'].append({'clip': c, 'video': video_name,
                                'date': datetime.date.today().isoformat()})
    _save(reg)


def backfill(root=None, write=False):
    """Register the clips of every build on disk that the registry never heard about.

    reserve() only knows what it recorded after it landed. Every folder built before that carries
    its own base_ids.json, and a picker that cannot see those files will happily reuse their
    footage: on Dec 6 the الحديد long picked a clip الرحمن's short already used, because that
    short's folder was never in the registry. The folders are the record; this reads them.
    """
    root = root or D
    reg = _load()
    have = {u['clip'] for u in reg['used']}
    added = []
    for p in sorted(glob.glob(os.path.join(root, 'surah*', '*', 'base_ids.json'))):
        try:
            ids = json.load(open(p, encoding='utf-8'))['ids']
        except Exception:
            continue
        rel = os.path.relpath(p, root).split(os.sep)
        video = '%s/%s' % (rel[0], rel[1]) if len(rel) > 1 else rel[0]
        when = datetime.date.fromtimestamp(os.path.getmtime(p)).isoformat()
        for c in ids:
            if c in have:
                continue
            reg['used'].append({'clip': c, 'video': video, 'date': when})
            have.add(c)
            added.append((c, video))
    if write and added:
        _save(reg)
    return added


def release(video_name):
    """Free every clip recorded for a video whose render failed or was scrapped."""
    reg = _load()
    keep = [u for u in reg['used'] if u.get('video') != video_name]
    dropped = len(reg['used']) - len(keep)
    reg['used'] = keep
    _save(reg)
    return dropped


DENY = os.path.join(D, 'deny.json')


def _denied():
    """Clips rejected by a gate at build time, not only on a contact sheet.

    The readability gate is the only thing that sees a clip on the real canvas, and when it fails
    the build used to raise and leave the footage in the pool for the next day. A rejection that
    does not follow the clip is not a rejection: this file is where a failed render puts it.
    """
    try:
        return {d['clip'] for d in json.load(open(DENY, encoding='utf-8'))}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def deny(clips, reason):
    """Record clips that failed a gate, so no later build picks them again."""
    rows = []
    try:
        rows = json.load(open(DENY, encoding='utf-8'))
    except (OSError, ValueError):
        rows = []
    have = {r['clip'] for r in rows}
    added = []
    for c in clips:
        if c not in have:
            rows.append({'clip': c, 'reason': reason,
                         'date': datetime.date.today().isoformat()})
            added.append(c)
    if added:
        json.dump(rows, open(DENY, 'w'), ensure_ascii=False, indent=1)
    return added


# Prepared segments live here: see _segment for why this cache exists.
CACHE = os.path.join(D, '.bgcache')
# A background may not be stretched more than this (Main, Dec 9): the look he approved is natural
# continuous footage, and a clip slowed 4x is slow motion, which nobody notices until a viewer sees
# the trees moving wrong. Over this the slot is refused by name, never quietly stretched.
#
# Raised to 1.8 on Dec 11 (Main, 02:14: a shorter clip may be stretched further IF the picture still
# moves and never freezes - measure it, and go back to 1.5 if the slower drift reads as a still).
# Measured before the change on two pool clips, slowed with the same filter this file uses and
# sampled once a second: clouds 5.30 -> 3.99 mean grey levels of change per second, waves 6.89 ->
# 6.17, and no one-second interval anywhere near zero in either. Movement holds; 2.25 measured the
# same way also held. The limit is the LOOK, and the number that decided it is the runway below.
# Effect on the stock: clips needed for a 54 s video drop from 36 s to 30 s of source, which takes
# the qualifying pool from 122 clips (20.3 days at 6 a day) to 152 (25.3 days).
MAX_SLOW = 1.8
SLOW_LOG = os.path.join(D, 'slow_refusals.jsonl')
DUR_CACHE = os.path.join(HERE, 'pool_durations.json')

TARGET_LUMA = 0.22  # white Arabic text must stay readable: darken bright clips down to this mean
# The format, not a tuning knob: one clip per video. A build that asks for more is a build that
# would cut between shots, which the owner ruled out on Dec 8.
CLIPS_PER_VIDEO = 1


def clip_url(slug):
    """Where a pool slug downloads from. Two free sources now, and the slug says which.

    Mixkit carries the same licence position as Coverr (free for commercial use, no attribution,
    no watermark), so the pool takes both; the slug's prefix is the only thing that differs.
    """
    if slug.startswith('pexels-'):
        # pexels-<id>-<descriptive-slug>: the id is what the download route needs, and the words
        # are kept so a rejected clip can be identified later. That route answers 302 to the
        # original file on videos.pexels.com; Pexels' licence is free for commercial use with no
        # attribution required, the same position as Coverr and Mixkit.
        vid = slug[len('pexels-'):].split('-', 1)[0]
        return 'https://www.pexels.com/download/video/%s/' % vid
    if slug.startswith('mixkit-'):
        vid = slug.rsplit('-', 1)[-1]
        return 'https://assets.mixkit.co/videos/%s/%s-1080.mp4' % (vid, vid)
    return 'https://cdn.coverr.co/videos/%s/1080p.mp4' % slug


def _mean_luma(src):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', '2', '-i', src, '-frames:v', '1',
                        '-vf', 'scale=1:1,format=gray', '-f', 'rawvideo', '-'],
                       capture_output=True, check=True)
    return r.stdout[0] / 255.0 if r.stdout else 0.3


def _segment(clip, out, grade, maxlen=10):
    """Scale and grade one clip as a continuous passage. Cached per clip and canvas.

    Scaling a 1080p clip to the canvas and reversing it is the slowest step in a build, about
    forty seconds each, and three of them do not fit in one tool call's wall clock. A build that
    was killed therefore restarted from nothing and could never finish a long background. The
    result is a pure function of the clip, the canvas and the grade, so it is kept in a cache and
    reused: a killed run now resumes where it stopped. The cache is written through a .part name
    so a half-written segment can never be mistaken for a finished one.
    """
    # No reverse and no loop any more (FORMAT.md rule 5, owner Dec 8): the clip is used as one
    # continuous passage, so nothing has to be held in memory and the cap only bounds the cache
    # file. 30 s is plenty of source for the slowed fill below and keeps each segment small.
    # 60 s for a vertical canvas, not 30 (Dec 8): the segment has to encode inside one tool call or
    # a killed build restarts it from zero, and 30 s of 1080x1920 takes about forty seconds while
    # 120 s would take about two and a half minutes and could never finish. 60 s halves the slow
    # factor a 110 s background needs (3.67x becomes 1.83x), and slowing is what turns a brief still
    # passage into a visible freeze that the no-repeat check then refuses.
    # Measured Dec 9 on the real canvas (1044x1878 inset, crf 18 veryfast): one 10 s chunk costs
    # 21-27 s of wall clock, about 0.4x realtime, so 60 s of vertical source is roughly 145 s of
    # encoding and cannot land inside one tool call. The chunks are cached, so that cost is paid
    # once and resumes after a kill; the cap stays because it bounds one call, not because 60 s is
    # a hard limit. A source shorter than maxlen yields empty chunks past its end and a segment
    # shorter than asked (measured: a 17.8 s clip asked for 60 s gave 20 s of picture in two chunks
    # and four empty ones). _piece then slows what it got by share/seg_s, so the pool picker still
    # has to prefer clips at least as long as the short.
    maxlen = min(maxlen, 120 if W > H else 60)
    src = f'{D}/pool/{clip}.mp4'
    cache = os.path.join(CACHE, '%s_%dx%d_%d_%d_pass2.mp4' % (clip, W, H, maxlen, 1 if grade else 0))
    if os.path.exists(cache) and os.path.getsize(cache) > 10000:
        shutil.copyfile(cache, out)
        return
    os.makedirs(CACHE, exist_ok=True)
    k = min(1.0, TARGET_LUMA / max(_mean_luma(src), 0.01))
    parts = ([GRADE] if grade else []) + ([f"lutyuv=y=val*{k:.3f}"] if k < 0.999 else [])
    g = (','.join(parts) + ',') if parts else ''
    # format=yuv420p comes before the grade, not after: a 10-bit source clip made the grade
    # filters fail instantly (ffmpeg exit 234, no message), which killed a whole background build.
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,"
          f"format=yuv420p,{g}null")
    # Encoded in chunks, the way _piece already is (Main, Dec 8): a monolithic segment cannot
    # finish inside one tool call once the canvas is vertical and the source is 1080x1920 - 48 s
    # of it runs past a hundred seconds - and a killed build threw the .part away and started
    # from zero, so a Pexels clip could never produce a background at all. Each chunk is cached
    # under its own name and a .part name while in flight, so a killed run resumes where it
    # stopped. Ten seconds of a vertical canvas encodes in about twenty, and the chunks are
    # concatenated with -c copy, so the segment is the same file either way.
    chunk_len = 10.0 if H > W else 60.0
    n = int(maxlen // chunk_len) + (1 if maxlen % chunk_len > 0.1 else 0)
    chunk_files = []
    for i in range(max(1, n)):
        cstart = i * chunk_len
        clen = min(chunk_len, maxlen - cstart)
        if clen <= 0.1:
            break
        cf = '%s.c%02d.mp4' % (cache, i)
        got = _dur(cf) if os.path.exists(cf) and os.path.getsize(cf) > 10000 else None
        if got is not None and abs(got - clen) <= 1.0:
            chunk_files.append(cf)
            continue
        cpart = cf + '.part.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', '%.3f' % cstart, '-t', '%.3f' % clen,
                        '-i', src, '-vf', vf,
                        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', cpart], check=True)
        os.replace(cpart, cf)
        chunk_files.append(cf)
    lst = cache + '.list.txt'
    open(lst, 'w').write(''.join("file '%s'\n" % f for f in chunk_files))
    tmp = cache + '.part.mp4'  # keep the .mp4 extension: ffmpeg cannot infer a muxer for '.part'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', tmp], check=True)
    os.replace(tmp, cache)
    shutil.copyfile(cache, out)


def _dur(path):
    """Duration in seconds, or None. Used by the piece cache to catch a stale or short file."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return float((r.stdout or '').strip())
    except ValueError:
        return None


def _piece_key(clip, grade):
    """The cache key: clip, canvas and grade. Deliberately NOT the length.

    The length used to be in the name, and a two second drift in the surah total (1821.98 s to
    1823.98 s) moved every key by a third of a second. The cache then never hit, every pass
    re-encoded from zero, and a 30 minute build spent six passes with seven finished pieces and no
    base.mp4 to show for it. Length belongs in the self-check, not in the identity.
    """
    return os.path.join(CACHE, 'piece_%s_%dx%d_%d_pass2.mp4' % (clip, W, H, 1 if grade else 0))


def _piece(clip, seg, out, share, grade):
    """Stretch one prepared segment to its share of the timeline as ONE continuous passage.

    Rule 5 (owner, Dec 8): the background runs continuously for the whole video and never visibly
    repeats, restarts or reverses inside it. So the segment is played exactly once: when it is
    longer than the share, a continuous window of it is taken; when it is shorter, the same
    passage is slowed to fill the share (setpts) with frames blended, never looped back.

    Cached in resumable chunks, keyed by clip, canvas and grade, with the wanted length checked
    against the piece that is found.
    """
    cache = _piece_key(clip, grade)
    os.makedirs(CACHE, exist_ok=True)
    if os.path.exists(cache) and os.path.getsize(cache) > 10000:
        got = _dur(cache)
        if got is not None and abs(got - share) <= 1.0:
            shutil.copyfile(cache, out)
            return 'hit'
        print('piece cache stale: %s is %s s, wanted %.1f s - rebuilding it'
              % (os.path.basename(cache), 'unreadable' if got is None else '%.1f' % got, share),
              flush=True)
        os.remove(cache)
    # An older key that still carries the right length: adopt it instead of paying for it twice.
    legacy = '%s/piece_%s_%dx%d_*_%d.mp4' % (CACHE, clip, W, H, 1 if grade else 0)
    for cand in sorted(glob.glob(legacy)):
        got = _dur(cand)
        if got is not None and abs(got - share) <= 1.0:
            shutil.copyfile(cand, cache)
            shutil.copyfile(cache, out)
            print('piece cache adopted: %s -> %s (%.1f s)'
                  % (os.path.basename(cand), os.path.basename(cache), got), flush=True)
            return 'adopted'
    # One chunk has to finish inside one tool call or nothing accumulates: a chunk killed
    # half-encoded is re-encoded from zero next time, so a piece whose single chunk ran longer
    # than the call could never be built at all - which is exactly what happened to the first
    # 62 s vertical cut, five calls in a row with no file to show for it. Ten seconds of a
    # 1080x1920 canvas encodes in about twenty; the chunks are concatenated, so the piece is the
    # same file either way.
    # One pass only. factor > 1 means the same passage is slowed to fill the share; the whole
    # source is used exactly once either way, so there is nothing to loop back to.
    seg_s = _dur(seg) or 0.0
    if seg_s <= 0:
        raise RuntimeError('segment %s is unreadable' % seg)
    factor = max(1.0, share / seg_s)
    chunk = 10.0 if H > W else 60.0
    chunks, t, i = [], 0.0, 0
    while t < share - 0.01:
        n = min(chunk, share - t)
        ch = '%s.c%02d.mp4' % (cache, i)
        if os.path.exists(ch) and os.path.getsize(ch) > 10000:
            got = _dur(ch)
            if got is None or abs(got - n) > 1.0:
                print('piece chunk stale: %s - re-encoding it' % os.path.basename(ch), flush=True)
                os.remove(ch)
        if not (os.path.exists(ch) and os.path.getsize(ch) > 10000):
            tmp = ch + '.part.mp4'
            pull = 0.0
            for attempt in (1, 2, 3):
                # Frame count, not seconds, so the concatenated piece is exact. Each chunk reads
                # its own slice of the source (the slice that covers this part of the output
                # timeline) and stretches it, so the chunks join as one continuous passage.
                frames = int(round(n * 30))
                # The slice start must stay inside the clip. Rounding the accumulated time can push
                # t/factor past the end on the last chunk, and an empty slice encodes to nothing:
                # a 76.7 s share came out 75.0 s and the whole build refused. Holding the start
                # 0.25 s inside the clip always leaves real frames to fill the chunk, and the
                # overlap is with the frames just before it, far too short for the no-repeat check
                # (which compares frames more than two seconds apart) to see.
                src_ss = max(0.0, min(t / factor, max(0.0, seg_s - 0.25)) - pull)
                src_t = min(seg_s, (t + n) / factor + 0.05) - src_ss
                vf = 'setpts=PTS*%.6f,minterpolate=fps=30:mi_mode=blend' % factor if factor > 1.0005 else 'null'
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', '%.3f' % src_ss,
                                '-t', '%.3f' % max(0.05, src_t), '-i', seg,
                                '-vf', vf, '-frames:v', str(frames), '-r', '30',
                                '-c:v', 'libx264', '-preset', 'veryfast',
                                '-crf', '20', '-pix_fmt', 'yuv420p', tmp], check=True)
                # The stretch can still come up short when the source runs out under the last
                # chunk: a 76.7 s share came out 75.0 s and refused the whole build. Reach
                # further back for source and try again; -frames:v keeps the length exact, so
                # the only effect is a slightly earlier slice on the tail of the piece.
                got = _dur(tmp)
                if got is not None and got < n - 0.10 and attempt < 3:
                    pull += (n - got) * factor + 0.3
                    print('  chunk %s came out %.1f of %.1f s: reaching %.1f s further back'
                          % (os.path.basename(ch), got, n, pull), flush=True)
                    continue
                try:
                    os.replace(tmp, ch)
                    break
                except FileNotFoundError:
                    # Another process using the same cache moved the .part out from under this
                    # one, which happens when a killed build leaves an orphan still encoding.
                    # One retry, then fail loudly rather than leave a piece that is quietly short.
                    if attempt == 3:
                        raise RuntimeError('chunk %s never appeared; another build may be '
                                           'writing this cache' % os.path.basename(ch))
                    print('  chunk %s vanished, re-encoding once' % os.path.basename(ch), flush=True)
        chunks.append(ch)
        t += n
        i += 1
    lst = cache + '.list.txt'
    with open(lst, 'w') as fh:
        fh.write(''.join("file '%s'\n" % c for c in chunks))
    tmp = cache + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', tmp], check=True)
    got = _dur(tmp)
    # The share is the video length plus two seconds of headroom, so a piece is only a fault when
    # it is shorter than the video itself (share - 2): that is when the background runs out under
    # the last seconds of the video. A piece a little longer is harmless, since the render reads
    # exactly the length it needs, and per-chunk frame rounding lands the total a few tenths either
    # side of the share (112.6 wanted, 111.5 built, refused for 0.1 s over a one-second tolerance).
    if got is None or got < share - 2.0:
        raise RuntimeError('piece came out %s s, wanted %.1f s: %s'
                           % ('unreadable' if got is None else '%.1f' % got, share, cache))
    os.replace(tmp, cache)
    shutil.copyfile(cache, out)
    return 'built'


def never_repeats(path, fps=1, gap=2.0, size=32):
    """Prove a background never visibly repeats, restarts or reverses (FORMAT.md rule 5).

    Samples one frame a second, hashes each at 32x32 grey, and reports a pair of identical frames
    more than `gap` seconds apart (a loop or a restart) or a sequence that mirrors itself (a
    ping-pong). Adjacent near-identical frames from the slowed fill are not a repeat and are not
    reported. Returns {'ok': bool, ...}; the build refuses a background that fails this.
    """
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vf',
                        'fps=%s,scale=%d:%d,format=gray' % (fps, size, size),
                        '-f', 'rawvideo', '-'], capture_output=True)
    raw = r.stdout
    n = size * size
    frames = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    if len(frames) < 4:
        return {'ok': False, 'why': 'only %d frames sampled' % len(frames), 'frames': len(frames)}
    # A repeat is a stretch of the picture coming back, not one frame looking like another: a
    # slowed passage is full of similar consecutive frames and that is not a loop. Measured on
    # this footage, the same source frame re-encoded differs by under 0.4 grey levels and a slowed
    # neighbour by about 1.8, so the run test uses a 1.0 tolerance over three frames.
    def mae(a, b):
        return sum(abs(x - y) for x, y in zip(a, b)) / float(len(a))
    run, tol = 3, 1.0
    n = len(frames)
    for i in range(n - run + 1):
        for j in range(i + run, n - run + 1):
            if (j - i) <= gap:
                continue
            if all(mae(frames[i + k], frames[j + k]) < tol for k in range(run)):
                return {'ok': False, 'frames': n, 'repeat_at_s': (i, j)}
    # A ping-pong that covers the whole video has no run to compare with itself; it mirrors. Two
    # frames either side of the turning point are the same picture, so the sequence is checked for
    # symmetry as well.
    for i in range(n // 2):
        if mae(frames[i], frames[n - 1 - i]) < tol:
            return {'ok': False, 'frames': n, 'palindrome_at_s': i}
    return {'ok': True, 'frames': n}


class Rule5Error(RuntimeError):
    """The footage cannot be stretched into a continuous passage: it repeats or mirrors itself."""

    def __init__(self, msg, clips, check):
        super().__init__(msg)
        self.clips = list(clips)
        self.check = check


def shape(path):
    """The "W,H" of a file's first video stream, or '' when it cannot be read.

    A supplied background has to be the inset the render draws it into, not the canvas around it:
    on Dec 11 a drift built at 1024x576 (the canvas) was handed to a render whose mask is 988x534
    (the inset), and the alphamerge filter refused every frame - after the prep and the background
    had been built. Fail before the copy, not inside the render.
    """
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    out = (r.stdout or '').strip()
    return out.splitlines()[0].strip() if out else ''


def judge_base(path, ids=None):
    """Judge a background that is already on disk, by the rule its kind is judged by.

    make_background judges what it cuts, and nothing judged a base that was already there: the
    cached path re-rendered from it as long as it was newer than the audio. On Dec 10 a long
    shipped over a base that loops. Pool footage must still never visibly repeat; a drift base
    must still travel forward, and the loop guard cannot judge that footage at all.
    """
    if ids and str(ids[0]).startswith('drift:'):
        return drifts_forward(path)
    return never_repeats(path)


def make_background(out, duration, video_name, n_clips=CLIPS_PER_VIDEO, grade=True, clips=None):
    """Cut a rule-5 background, moving on to other footage when one clip cannot carry it.

    A clip that is a still, or that only breathes by a pixel, becomes a visibly frozen passage
    once it is stretched to the length of the video: the guard sees the same picture twice and
    refuses it. That is the footage being wrong for the format, not the build being wrong, so the
    clip is denied (no later video inherits it), the reservation is freed, and a fresh one is
    cut. Before this, a single static clip failed a whole slot and the slot never went out.
    """
    tries = max(1, int(os.environ.get('AYAT_BG_TRIES', '4')))
    last = None
    for attempt in range(1, tries + 1):
        try:
            return _make_background_once(out, duration, video_name, n_clips=n_clips, grade=grade,
                                        clips=clips)
        except Rule5Error as exc:
            last = exc
            # The refused file must not stay on disk: make_short's reuse check trusts any base.mp4
            # newer than the audio, so a looping one left behind would be rendered into the slot.
            try:
                os.remove(out)
            except OSError:
                pass
            deny(exc.clips, 'rule 5 on %s (%s)' % (video_name, exc.check))
            release(video_name)
            print('background %s fails rule 5 (%s): denied %s, cutting a fresh one (attempt %d of %d)'
                  % (out, exc.check, exc.clips, attempt, tries), flush=True)
            clips = None
    raise RuntimeError('no footage in the pool can carry %s as one continuous passage after %d '
                       'tries (last: %s)' % (video_name, tries, last))


def _make_background_once(out, duration, video_name, n_clips=CLIPS_PER_VIDEO, grade=True, clips=None):
    """Pick one unused clip, build the whole background video of `duration` s at `out`.

    One clip as one continuous passage for the full length (FORMAT.md rules 1-5). Asking for more
    than CLIPS_PER_VIDEO is refused here instead of producing a video that cuts between shots.

    `clips` lets the caller reserve and clear the look gate before this expensive build starts:
    a build that is killed halfway must not leave a pick nobody has looked at, which is exactly
    what happened on Dec 6 when the timeout landed inside this function and the gate line was
    never reached.
    """
    if n_clips != CLIPS_PER_VIDEO:
        raise RuntimeError(
            'one background per video is the format (FORMAT.md, owner Dec 8): asked for %d clips '
            'for %s. Pass one clip; a video that cuts between shots must not be built.'
            % (n_clips, video_name))
    share = duration / n_clips
    # The slow ceiling, applied where the pick happens: a clip shorter than share/MAX_SLOW would
    # have to be stretched past the approved look, so the picker refuses it by name (Main, Dec 9).
    need_s = share / MAX_SLOW
    clips = list(clips) if clips else reserve(video_name, n_clips, need_s=need_s, want_s=share)
    assert_fresh(clips, video_name)          # never build on a background that has been published
    tmp = tempfile.mkdtemp()
    pieces = []
    statuses = {}
    for i, c in enumerate(clips):
        seg = f'{tmp}/seg{i}.mp4'
        _segment(c, seg, grade, maxlen=min(120, max(10, int(duration))))
        piece = f'{tmp}/piece{i}.mp4'
        statuses[c] = _piece(c, seg, piece, share, grade)
        pieces.append(piece)
    built = [c for c, s in statuses.items() if s == 'built']
    # Said out loud on every pass, and logged, because a silent full rebuild is how two nights
    # disappeared: seven finished pieces, no base.mp4, and nothing in any report saying so.
    if built:
        print('WARNING background cache: %d of %d pieces had to be rebuilt (wanted %.1f s each): %s'
              % (len(built), len(clips), share, ', '.join(built)), flush=True)
    else:
        print('background cache: %d of %d pieces reused (%.1f s each)'
              % (len(clips), len(clips), share), flush=True)
    try:
        with open(os.path.join(D, 'bgcache_log.jsonl'), 'a') as fh:
            fh.write(json.dumps({'ts': datetime.datetime.now().astimezone()
                                 .isoformat(timespec='seconds'), 'name': video_name,
                                 'wanted_s': round(share, 3), 'clips': len(clips),
                                 'rebuilt': built, 'statuses': statuses},
                                ensure_ascii=False) + '\n')
    except Exception as exc:                    # a log that cannot be written must not stop a build
        print('  warning: could not write bgcache_log.jsonl: %s' % exc, flush=True)
    lst = f'{tmp}/list.txt'
    open(lst, 'w').write(''.join(f"file '{p}'\n" for p in pieces))
    # Written through a .part name and renamed: a build killed inside this concat used to leave a
    # base.mp4 that was newer than the audio and short, which the reuse check then trusted.
    part = out + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', part], check=True)
    os.replace(part, out)
    if not (os.path.exists(out) and os.path.getsize(out) > 0):
        release(video_name)
        raise RuntimeError(f'background render produced no file: {out} (clips released)')
    # Rule 5 is checked on the finished file, not assumed from the filters: a background that
    # visibly loops, restarts or reverses must not reach a render (FORMAT.md, owner Dec 8).
    chk = never_repeats(out)
    if not chk['ok']:
        raise Rule5Error('background %s fails rule 5 (%s): it must run as one continuous '
                         'passage, never looping or reversing' % (out, chk), clips, chk)
    return clips


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--backfill':
        got = backfill(write='--write' in sys.argv)
        for c, v in got:
            print('%-52s %s' % (c, v))
        print('%d clip(s) %s' % (len(got), 'recorded' if '--write' in sys.argv else 'missing (pass --write to record them)'))
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == '--check':
        used = len(_load()['used'])
        free = free_clips()
        # --min-free N fails loudly so the evening prep run notices a thin pool before a
        # 5 AM slot discovers it. Days are counted at 3 clips per short.
        need = None
        if '--min-free' in sys.argv:
            need = int(sys.argv[sys.argv.index('--min-free') + 1])
        # The pool is spent three clips per video and three videos a day (two shorts and the
        # noon long), so a clip count is not a day count. Report both, honestly.
        per_video = int(os.environ.get('AYAT_CLIPS_PER_VIDEO', str(CLIPS_PER_VIDEO)))
        per_day = per_video * int(os.environ.get('AYAT_VIDEOS_PER_DAY', '3'))
        out = {'used': used, 'free': len(free), 'videos_left': len(free) // per_video,
               'days_left': len(free) // per_day}
        if need is not None:
            out['min_free'] = need
        out['free_clips'] = free
        print(json.dumps(out, indent=1))
        sys.exit(1 if (need is not None and len(free) < need) else 0)
    if len(sys.argv) > 1 and sys.argv[1] == '--retired':
        rows = retired()
        total = sum(r['bytes'] for r in rows)
        if '--json' in sys.argv:
            print(json.dumps({'count': len(rows), 'bytes': total, 'clips': rows}, indent=1))
        else:
            for r in rows:
                print('%-64s %8.1f MB' % (r['clip'], r['bytes'] / 1e6))
            print('%d clip(s), %.2f GB' % (len(rows), total / 1e9))
        sys.exit(0)
    # usage: backgrounds.py OUT SECONDS NAME [N_CLIPS]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else CLIPS_PER_VIDEO
    print(make_background(sys.argv[1], float(sys.argv[2]), sys.argv[3], n))


def drifts_forward(path, size=512, step=30, min_total_frac=0.25):
    """Prove that a still-based background travels forward only, and really travels.

    The loop guard cannot judge this footage: it catches a picture coming back by comparing frames
    seconds apart, and a slow drift across one large frame makes frames seconds apart look nearly
    identical on purpose. So a drift is proved differently - sample the picture once a second,
    measure how far the columns of the image have moved between samples `step` seconds apart, and
    require every step to be forward and the total travel to be a real fraction of the frame width.
    A frozen still scores zero; a pan that reverses or returns scores a negative step.
    """
    import numpy as np
    # Read the samples as they arrive and keep only one column profile per second. The first
    # version held every frame twice - 578 MB of raw bytes, then 2.3 GB as float32 - so a full
    # 2204 s long could not be judged on this box at all ("needs about 2 GB and gets killed"), and
    # a drift long was judged on a 300 s slice instead. A slice cannot pass a whole-video travel
    # threshold, so the test had to be skipped exactly where it mattered most. Streaming costs
    # 4.5 MB for the same length and judges the whole thing.
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-vf',
                             'fps=1,scale=%d:%d,format=gray' % (size, size), '-f', 'rawvideo', '-'],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = size * size
    prof = []
    buf = b''
    while True:
        chunk = proc.stdout.read(n * 32)
        if not chunk:
            break
        buf += chunk
        k = len(buf) // n
        for i in range(k):
            f = np.frombuffer(buf[i * n:(i + 1) * n], dtype=np.uint8).reshape(size, size)
            prof.append(f.mean(axis=0, dtype=np.float32))
        buf = buf[k * n:]
    proc.stdout.close()
    proc.wait()
    if len(prof) <= step + 1:
        return {'ok': False, 'why': 'only %d samples' % len(prof)}
    prof = np.stack(prof)
    shifts = []
    for i in range(0, len(prof) - step, step):
        a, b = prof[i], prof[i + step]
        best, best_s = None, 0
        for s in range(0, 41):                     # forward only: the picture slides left
            if s >= size - 1:
                break
            d = float(np.abs(a[s:] - b[:size - s]).mean())
            if best is None or d < best:
                best, best_s = d, s
        shifts.append(best_s)
    total = sum(shifts)
    still = [s for s in shifts if s <= 0]
    ok = total >= min_total_frac * size and not still
    return {'ok': ok, 'samples': len(prof), 'steps': shifts, 'total_px': total,
            'size': size, 'still_steps': len(still)}


def make_drift_background(out, duration, frame_path, width=1024, height=576, fps=30,
                          window=(1280, 720)):
    """Build a still-drift background: one large frame, one continuous forward move.

    Used when no footage in the pool is long enough to carry a whole long video at a believable
    speed. The frame is reduced into the output size (never blown up), and the visible window
    slides across it once from left to right - it never returns, so there is nothing to repeat.
    The result is checked with drifts_forward, not with the loop guard, for the reason given there.
    """
    w, h = window
    frames = int(round(duration * fps))
    part = out + '.part.mp4'
    # The same darkening _segment applies to a pool clip (Main, Dec 8). A hand-built drift used to
    # go through untouched, and a bright frame under white Arabic reached the finished long: the
    # readability gate refused it at mean luma 0.525 against the 0.22 target. One constant, both
    # routes, so a background can never be brighter than the house look just because of how it was
    # made. The frame is reduced into the output size first, so this measures what the video shows.
    # Measured on the window the video actually shows, not the whole frame: a large picture can be
    # mostly dark and still open on a bright corner, and the first version of this darkening used
    # the whole-frame mean, so a testsrc2 frame at 0.30 came out at 0.70 on screen.
    # Darkened to the same TARGET_LUMA _segment uses, and measured the only way that cannot
    # disagree with the readability gate: on encoded output. A whole-frame mean read 0.30 on a
    # frame that showed 0.70 on screen, and a 1x1 crop probe then overshot to 0.10, so the first
    # encode is made undarkened, measured, and re-encoded with the factor that lands it on target.
    # At most two encodes, and the second only when the frame is brighter than the house look.
    def _encode(suffix, dest):
        vf = ("loop=loop=-1:size=1:start=0,fps=%d,crop=%d:%d:x='(iw-%d)*t/%.3f':y='(ih-%d)/2',"
              'scale=%d:%d:flags=lanczos' + suffix) % (fps, w, h, w, duration, h, width, height)
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', frame_path, '-vf', vf,
                        '-frames:v', str(frames), '-c:v', 'libx264', '-crf', '20',
                        '-preset', 'veryfast', '-pix_fmt', 'yuv420p', dest], check=True)

    # Iterated on measured output rather than solved in one step: lutyuv does not scale the
    # measured luma linearly once the limited-range floor is involved, and a single computed factor
    # landed at 0.098 against a 0.22 target. Three encodes at most, and it stops as soon as the
    # frame is within 0.04 of the target.
    k = 1.0
    for _ in range(3):
        _encode('' if k >= 0.999 else ',lutyuv=y=val*%.4f' % k, part)
        lit = _mean_luma(part)
        if abs(lit - TARGET_LUMA) <= 0.04:
            break
        # The response is steeper than linear: measured 0.702 at k=1, 0.42 at k=0.70, 0.098 at
        # k=0.313, about k**1.6, so a plain linear correction crawls. Correcting in that space
        # lands in one or two steps instead of five.
        k = max(0.02, min(1.0, k * (TARGET_LUMA / max(lit, 0.01)) ** 0.625))
    os.replace(part, out)
    chk = drifts_forward(out)
    if not chk['ok']:
        try:
            os.remove(out)
        except OSError:
            pass
        raise RuntimeError('drift background %s does not travel forward (%s)' % (out, chk))
    print('drift background: %s %.1f s, %s' % (out, duration, chk), flush=True)
    return chk
