#!/usr/bin/env bash
# Frame rate of a play session, from its frame log (victory-play-coasting.sh
# keeps one per session it plays, in victory-data/sessions/<date>-<profile>/:
# a line per frame the title presented, with its draws and, with frame
# generation, the frames generated beside it).
#   ./victory-session.sh                 the last session
#   ./victory-session.sh <session dir>   that session
#   ./victory-session.sh --all           every session so far, one line each
# Only frames in the world count (2,000 draws or more: not menus, the map,
# loading screens), and not frames of 5 s or more (nothing presented: the
# window hidden or the screen locked). Rendered: per frame, as fps:
#   1% low / 10% low   the slowest 1% / 10% of frames, their average
#   avg                frames / time
#   median             the middle frame
#   top 10%            the fastest 10% of frames, their average
#   >50ms/min          frames of 50 ms or more (hitches), a minute
# On screen (frame generation only, rendered + generated frames): the same,
# over one-second stretches all in the world, each counted once.
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
exec python3 -I - "$HERE/victory-data/sessions" "$@" <<'EOF'
import gzip, os, sys

sessions, args = os.path.abspath(sys.argv[1]), sys.argv[2:]
table = os.path.join(sessions, 'sessions.tsv')
COLS = ['session', 'profile', 'world_min', 'low1', 'low10', 'avg', 'median', 'top10', 'hitches_min',
        'screen_low10', 'screen_avg', 'screen_median', 'screen_top10', 'draws', 'errors']
HEAD = ['session', 'profile', 'min', '1%low', '10%low', 'avg', 'median', 'top10%', '>50ms/min',
        'screen 10%low', 'avg', 'median', 'top10%', 'draws', 'errors']

def show(rows):
    w = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(HEAD)]
    print('rendered fps, in the world' + ' ' * 4 + '(on screen: with frame generation)')
    for r in [HEAD] + rows:
        print('  '.join(c.rjust(w[i]) if i > 1 else c.ljust(w[i]) for i, c in enumerate(r)))

if args[:1] == ['--all']:
    if not os.path.exists(table):
        sys.exit('no sessions yet')
    rows = [l.rstrip('\n').split('\t') for l in open(table)][1:]
    if rows:
        show(rows)
    sys.exit(0)

if args:
    where = os.path.abspath(args[0])
else:
    dirs = sorted(d for d in os.listdir(sessions) if os.path.isdir(os.path.join(sessions, d))) if os.path.isdir(sessions) else []
    if not dirs:
        sys.exit('no sessions yet')
    where = os.path.join(sessions, dirs[-1])
frames = os.path.join(where, 'frames.csv')
if not os.path.exists(frames):
    sys.exit(f'no frame log in {where}')

# seconds, ms, draws[, generated]
rows = []
for line in open(frames):
    p = line.strip().split(',')
    if len(p) < 3 or not p[0][:1].isdigit():
        continue
    try:
        rows.append((float(p[0]), float(p[1]), int(p[2]), int(p[3]) if len(p) > 3 else 0))
    except ValueError:
        pass
# A frame of 5 s or more is not play: the window was hidden or the screen
# locked and nothing was presented (it would count as one frame of hours).
PAUSE = 5000
paused = [r for r in rows if r[1] >= PAUSE]
world = [r for r in rows if r[2] >= 2000 and r[1] < PAUSE]
if len(world) < 100:
    sys.exit(f'{where}: only {len(world)} frames in the world (of {len(rows)})')

def mean(v):
    return sum(v) / len(v)

ms = sorted(r[1] for r in world)
n = len(ms)
low1 = 1000 / mean(ms[n - max(1, n // 100):])
low10 = 1000 / mean(ms[n - max(1, n // 10):])
avg = 1000 * n / sum(ms)
median = 1000 / ms[n // 2]
top10 = 1000 / mean(ms[:max(1, n // 10)])
minutes = sum(ms) / 60000
hitches = sum(1 for t in ms if t >= 50) / minutes

# On screen: one-second stretches of the run, where every frame was in the world.
screen_cols = ['-'] * 4
if any(r[3] for r in rows):
    by_second = {}
    for seconds, t, draws, generated in rows:
        s = by_second.setdefault(int(seconds), [0.0, 0, 0, True])
        s[0] += t
        s[1] += 1
        s[2] += generated
        s[3] = s[3] and draws >= 2000 and t < PAUSE
    stretches = [(time, shown + made) for time, shown, made, inside in by_second.values() if inside and time > 500]
    if len(stretches) >= 10:
        fps = sorted(1000 * f / t for t, f in stretches)
        k = max(1, len(fps) // 10)
        total = 1000 * sum(f for _, f in stretches) / sum(t for t, _ in stretches)
        screen_cols = [f'{mean(fps[:k]):.1f}', f'{total:.1f}', f'{fps[len(fps) // 2]:.1f}', f'{mean(fps[-k:]):.1f}']

errors = 0
log = os.path.join(where, 'game.log.gz')
if os.path.exists(log):
    with gzip.open(log, 'rt', errors='replace') as f:
        errors = sum(1 for line in f if ' ERROR ' in line)

name = os.path.basename(where.rstrip('/'))
pf = os.path.join(where, 'profile')
profile = open(pf).read().strip() if os.path.exists(pf) else '?'
row = [name, profile, f'{minutes:.1f}', f'{low1:.1f}', f'{low10:.1f}', f'{avg:.1f}', f'{median:.1f}', f'{top10:.1f}',
       f'{hitches:.1f}', *screen_cols, str(sorted(r[2] for r in world)[n // 2]), str(errors)]
show([row])
if paused:
    print(f'left out: {len(paused)} frame(s) of 5 s or more, {sum(r[1] for r in paused) / 60000:.0f} min in all (nothing was presented: window hidden or screen locked)')
if os.path.dirname(where.rstrip('/')) == sessions:
    # One row a session: a session read again replaces its row.
    old = [l.rstrip('\n').split('\t') for l in open(table)][1:] if os.path.exists(table) else []
    if row not in old:
        kept = [r for r in old if r[0] != name] + [row]
        with open(table + '.new', 'w') as f:
            for r in [COLS] + sorted(kept):
                f.write('\t'.join(r) + '\n')
        os.replace(table + '.new', table)
EOF
