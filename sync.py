# Bring the local checkout up to date with origin/main without losing work.
#   python3 sync.py [--force]
#
# Commits are made through the GitHub web editor, so the local copy has to be pulled back into line
# afterwards. A plain `git reset --hard origin/main` did that, and twice it also silently dropped
# the post lines written to posts.jsonl since the last commit, which is how a Pinterest pin went
# missing from the day's board. This refuses to reset while any file differs from origin/main and
# prints what differs; --force is the deliberate override.
import json, subprocess, sys


def git(*a):
    return subprocess.run(['git', *a], capture_output=True, text=True)


def rows_of(path):
    """The post rows in a log file, or none when it is missing or unreadable."""
    try:
        with open(path, encoding='utf-8') as fh:
            return [json.loads(l) for l in fh if l.strip()]
    except (OSError, ValueError):
        return []


def row_key(row):
    """What makes two post rows the same post: the platform, the URL, when it went out."""
    return (row.get('platform'), row.get('url') or row.get('status'), row.get('at'), row.get('slot'))


def clips_of(path):
    """The vetted clip list in a pool.json, or none when it is missing or unreadable."""
    try:
        with open(path, encoding='utf-8') as fh:
            return list(json.load(fh).get('clips') or [])
    except (OSError, ValueError):
        return []


def missing_rows(after, keep):
    """The rows of keep that are not in after, in their original order."""
    seen = {row_key(x) for x in after}
    return [x for x in keep if row_key(x) not in seen]


JUNK = ('__pycache__/', '.pyc', '.DS_Store', '.pytest_cache/')


def is_junk(path):
    return any(j in path for j in JUNK)


def main(argv):
    force = '--force' in argv
    f = git('fetch', 'origin', 'main')
    if f.returncode:
        print('fetch failed:', (f.stderr or f.stdout).strip())
        return 1
    lines = [l for l in git('status', '--porcelain').stdout.splitlines() if l.strip()]
    # Untracked files are local artifacts (pool_candidates.json is rewritten by every discover or
    # vet run), not divergences from origin. Treating them as differences made sync refuse to run
    # on Dec 5 until --force, which is exactly the flag that once dropped post lines.
    untracked = [l[3:].strip() for l in lines if l.startswith('??')]
    untracked = [p for p in untracked if not is_junk(p)]
    dirty = [l[3:].strip() for l in lines if not l.startswith('??')]
    dirty = [p for p in dirty if not is_junk(p)]
    differing = []
    for path in dirty:
        # Compare the working copy with origin's copy directly. `git diff` cannot do this for an
        # untracked file (it reads as deleted), and it flags a whitespace-only difference, both of
        # which happen routinely after a web-editor commit.
        up = git('show', 'origin/main:' + path)
        try:
            local = open(path, encoding='utf-8').read()
        except OSError:
            differing.append(path)
            continue
        if up.returncode or up.stdout.rstrip('\n') != local.rstrip('\n'):
            differing.append(path)
    if untracked:
        print('leaving untracked local files alone: ' + ', '.join(untracked))
    # --force must not be a way to lose the post log. A reset takes the working copy of
    # posts.jsonl back to origin and the rows logged since the last commit go with it: on Dec 6
    # the two 10 AM rows disappeared that way and had to be logged again from the URLs. Carry
    # them through the reset and say so, so the next commit picks them up.
    keep_rows = rows_of('posts.jsonl') if force and any('posts.jsonl' in p for p in differing) else []
    # pool.json is data too, and the same trap: a batch vetted on a contact sheet lives only in the
    # working copy until it is committed, and --force takes it back to origin. On Dec 6 ten clips
    # vetted at 10:36 were wiped by the 10:39 sync. The clip list is a union, so carrying it over
    # is always safe.
    keep_clips = clips_of('pool.json') if force and any('pool.json' in p for p in differing) else []
    if differing and not force:
        print('not resetting, these files differ from origin/main:')
        for path in differing:
            print('  ' + path)
        if any('posts.jsonl' in p for p in differing):
            print('posts.jsonl holds logged posts that a reset would drop: commit it first.')
        print('commit them through the GitHub editor, then run sync.py again (or pass --force).')
        return 1
    r = git('reset', '--hard', 'origin/main')
    if r.returncode:
        print('reset failed:', (r.stderr or r.stdout).strip())
        return 1
    head = git('log', '--oneline', '-1').stdout.strip()
    print('synced:', head)
    added = missing_rows(rows_of('posts.jsonl'), keep_rows)
    if added:
        with open('posts.jsonl', 'a', encoding='utf-8') as fh:
            for row in added:
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        print('kept %d logged post row(s) through the reset: commit posts.jsonl'
              % len(added))
    if keep_clips:
        now = clips_of('pool.json')
        have = set(now)
        new_clips = [c for c in keep_clips if c not in have]
        if new_clips:
            try:
                pool = json.load(open('pool.json', encoding='utf-8'))
            except (OSError, ValueError):
                pool = {'source': 'coverr', 'clips': []}
            pool['clips'] = now + new_clips
            with open('pool.json', 'w', encoding='utf-8') as fh:
                json.dump(pool, fh, indent=1)
                fh.write('\n')
            print('kept %d vetted clip(s) through the reset: commit pool.json' % len(new_clips))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
