#!/usr/bin/env python3
"""The stats window: a small floating window for the second screen.

    stats.py                 the window (waits for a game if none runs)
    stats.py --with-game     the same, and it closes when the game does
    stats.py --compact       starts small (the frame rate and one line)
    stats.py --session DIR   that session, not the newest
    stats.py --snapshot F    draws once into F (a PNG), with no window

What it shows comes from two places, both read, neither asked of the game:
  - the frame log of the session being played (victory-data/sessions/*/frames.csv,
    written about once a second by the coast builds when the session is kept);
  - the machine: the card's load, memory, temperature and power (sysfs), the
    processor's load and the memory in use (/proc).
So it costs the game nothing, and with a build that keeps no frame log it still
shows the machine.

The window: drag it anywhere (it remembers where), right click for its menu
(compact, size, always on top, the other screen, close). It never takes the
keyboard, so the game keeps it. It runs as an X window (XWayland): under
Wayland a window may not place itself or stay on top.
"""

import argparse
import collections
import glob
import json
import math
import os
import subprocess
import sys
import time

LAUNCHER = os.path.dirname(os.path.realpath(__file__))
HERE = os.path.dirname(LAUNCHER)
SESSIONS = os.path.join(HERE, "victory-data", "sessions")
sys.path.insert(0, LAUNCHER)
from bridge import brand, kept  # noqa: E402  (no window code in it)

PLACE = kept("launcher-stats.json", "gta-linux-stats.json")
# Held while a stats window is open (one at a time); it holds that window's pid.
LOCK = kept("launcher-stats.lock", "gta-linux-stats.lock")
GAME = r"victory\.exe (run|shaders|warm)"

# As victory-session.sh counts: a frame is "in the world" from 2000 draws, and
# a frame of 5 s or more is not play (nothing was presented).
WORLD_DRAWS = 2000
PAUSE_MS = 5000
HITCH_MS = 50
GRAPH_SECONDS = 30
MINUTE = 60
# Frame times in bins of 0.1 ms up to 500 ms: the session's lows without
# keeping (and sorting) every frame of a long session.
BIN_MS = 0.1
BINS = 5000

FULL = (440, 548)
COMPACT = (300, 92)
SIZES = (1.0, 1.25, 1.5, 2.0)

INK = (0.933, 0.945, 0.965)
DIM = (0.65, 0.69, 0.75)
FAINT = (0.48, 0.52, 0.58)
TEAL = (0.247, 0.816, 0.753)
CORAL = (1.0, 0.42, 0.24)
AMBER = (1.0, 0.72, 0.42)
SANS = "Ubuntu Sans"
MONO = "Ubuntu Sans Mono"


# What is read


class Frames:
    """The frame log of one session, read as it grows."""

    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, "frames.csv")
        self.offset = 0
        self.partial = b""
        self.recent = collections.deque()      # (seconds, ms, draws, generated), the last minute and a bit
        self.bins = [0] * (BINS + 1)           # world frames by frame time
        self.over = 0.0                        # the time of world frames past the last bin
        self.world = 0
        self.world_ms = 0.0
        self.hitches = 0
        self.frames = 0
        self.written = 0.0                     # when the log was last written (its own time)
        try:
            self.profile = open(os.path.join(folder, "profile"), encoding="utf-8").read().strip()
        except OSError:
            self.profile = os.path.basename(folder.rstrip("/"))

    def read(self):
        try:
            with open(self.path, "rb") as log:
                self.written = os.fstat(log.fileno()).st_mtime
                log.seek(self.offset)
                data = log.read()
        except OSError:
            return
        if not data:
            return
        self.offset += len(data)
        lines = (self.partial + data).split(b"\n")
        self.partial = lines.pop()
        for line in lines:
            parts = line.split(b",")
            if len(parts) < 3 or not parts[0][:1].isdigit():
                continue
            try:
                frame = (float(parts[0]), float(parts[1]), int(parts[2]), int(parts[3]) if len(parts) > 3 else 0)
            except ValueError:
                continue
            self.add(frame)
        last = self.recent[-1][0] if self.recent else 0.0
        while self.recent and self.recent[0][0] < last - MINUTE - 5:
            self.recent.popleft()

    def add(self, frame):
        _, ms, draws, _ = frame
        self.frames += 1
        self.recent.append(frame)
        if draws >= WORLD_DRAWS and ms < PAUSE_MS:
            self.world += 1
            self.world_ms += ms
            self.hitches += ms >= HITCH_MS
            index = int(ms / BIN_MS)
            if index >= BINS:
                self.bins[BINS] += 1
                self.over += ms
            else:
                self.bins[index] += 1

    # Figures

    def now(self):
        """The last second in the log: (fps, ms, draws, on-screen fps or None, in the world)."""
        if not self.recent:
            return None
        end = self.recent[-1][0]
        frames = [f for f in reversed(self.recent) if f[0] > end - 1.0]
        total = sum(f[1] for f in frames)
        if total <= 0:
            return None
        made = sum(f[3] for f in frames)
        draws = sorted(f[2] for f in frames)[len(frames) // 2]
        return (1000 * len(frames) / total, total / len(frames), draws,
                1000 * (len(frames) + made) / total if made else None, draws >= WORLD_DRAWS)

    def minute(self):
        """World frames of the last minute: (average, 10% low, 1% low) or None."""
        if not self.recent:
            return None
        end = self.recent[-1][0]
        times = sorted(f[1] for f in self.recent if f[0] > end - MINUTE and f[2] >= WORLD_DRAWS and f[1] < PAUSE_MS)
        if len(times) < 30:
            return None
        n = len(times)
        return (1000 * n / sum(times), 1000 / mean(times[n - max(1, n // 10):]), 1000 / mean(times[n - max(1, n // 100):]))

    def session(self):
        """World frames of the session: (average, 10% low, 1% low, hitches a minute, minutes) or None."""
        if self.world < 100:
            return None
        minutes = self.world_ms / 60000
        return (1000 * self.world / self.world_ms, self.low(10), self.low(100), self.hitches / minutes, minutes)

    def low(self, share):
        """The average frame rate of the slowest 1/share of the world frames."""
        want = max(1, self.world // share)
        left, total = want, 0.0
        if self.bins[BINS]:
            take = min(left, self.bins[BINS])
            total += take * self.over / self.bins[BINS]
            left -= take
        index = BINS - 1
        while left > 0 and index >= 0:
            take = min(left, self.bins[index])
            total += take * (index + 0.5) * BIN_MS
            left -= take
            index -= 1
        return 1000 * want / total if total else 0.0

    def graph(self):
        """(seconds before the newest frame, ms) for the graph."""
        if not self.recent:
            return []
        end = self.recent[-1][0]
        return [(end - f[0], f[1]) for f in self.recent if f[0] >= end - GRAPH_SECONDS]

    def clock(self):
        return self.recent[-1][0] if self.recent else 0.0


def mean(values):
    return sum(values) / len(values)


def newest_session():
    """The folder of the frame log written to last, or None."""
    logs = glob.glob(os.path.join(SESSIONS, "*", "frames.csv"))
    if not logs:
        return None
    return os.path.dirname(max(logs, key=lambda path: os.stat(path).st_mtime))


def game_running():
    try:
        return subprocess.run(["pgrep", "-f", GAME], capture_output=True, timeout=3).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class Machine:
    """The card and the processor, from sysfs and /proc."""

    def __init__(self):
        self.card = None
        for busy in sorted(glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")):
            self.card = os.path.dirname(busy)
            if number(os.path.join(self.card, "mem_info_vram_total")):
                break
        watch = glob.glob(os.path.join(self.card, "hwmon", "hwmon*")) if self.card else []
        self.hwmon = watch[0] if watch else None
        self.cpu_before = self.cpu_times()
        self.values = {}

    @staticmethod
    def cpu_times():
        try:
            with open("/proc/stat", encoding="ascii") as stat:
                fields = [int(v) for v in stat.readline().split()[1:9]]
        except (OSError, ValueError):
            return None
        return sum(fields), fields[3] + fields[4]

    def read(self):
        values = {}
        if self.card:
            values["gpu"] = number(os.path.join(self.card, "gpu_busy_percent"))
            used = number(os.path.join(self.card, "mem_info_vram_used"))
            total = number(os.path.join(self.card, "mem_info_vram_total"))
            if used is not None and total:
                values["vram"] = (used / 2**30, total / 2**30)
        if self.hwmon:
            degrees = number(os.path.join(self.hwmon, "temp1_input"))
            watts = number(os.path.join(self.hwmon, "power1_average"))
            if watts is None:
                watts = number(os.path.join(self.hwmon, "power1_input"))
            values["temp"] = None if degrees is None else degrees / 1000
            values["watts"] = None if watts is None else watts / 1e6
        times = self.cpu_times()
        if times and self.cpu_before and times[0] > self.cpu_before[0]:
            values["cpu"] = 100 * (1 - (times[1] - self.cpu_before[1]) / (times[0] - self.cpu_before[0]))
        else:
            values["cpu"] = self.values.get("cpu")
        self.cpu_before = times
        try:
            memory = {}
            with open("/proc/meminfo", encoding="ascii") as info:
                for line in info:
                    name, _, rest = line.partition(":")
                    if name in ("MemTotal", "MemAvailable"):
                        memory[name] = int(rest.split()[0])
            values["ram"] = ((memory["MemTotal"] - memory["MemAvailable"]) / 2**20, memory["MemTotal"] / 2**20)
        except (OSError, KeyError, ValueError):
            pass
        self.values = values


def number(path):
    try:
        with open(path, encoding="ascii") as value:
            return int(value.read().strip())
    except (OSError, ValueError):
        return None


class Reading:
    """All of it, read on each tick."""

    def __init__(self, session=None):
        self.fixed = session
        self.frames = None
        self.machine = Machine()
        self.looked = 0.0
        self.game = False
        self.game_asked = 0.0
        self.saw_game = False

    def tick(self):
        now = time.monotonic()
        if now - self.looked >= 2 or self.frames is None:
            self.looked = now
            folder = self.fixed or newest_session()
            if folder and (self.frames is None or os.path.abspath(folder) != os.path.abspath(self.frames.folder)):
                self.frames = Frames(folder)
        if now - self.game_asked >= 3:
            self.game_asked = now
            self.game = game_running()
            self.saw_game = self.saw_game or self.game
        if self.frames:
            self.frames.read()
        self.machine.read()

    def state(self):
        """("world" | "menu" | "still" | "waiting" | "ended", its words)."""
        frames = self.frames
        # The log is written about once a second while frames are presented.
        live = frames is not None and frames.frames and time.time() - frames.written < 2.5
        if live:
            now = frames.now()
            if now and now[4]:
                return "world", "In the world"
            return "menu", "Menu or loading"
        if self.fixed and frames is not None and frames.frames:
            return "ended", "Recorded session"
        if self.game:
            if frames is not None and frames.frames and time.time() - frames.written < 120:
                return "still", "No new frames"
            return "waiting", "Game running, no frame log"
        if frames is not None and frames.frames:
            return "ended", "Last session"
        return "waiting", "Waiting for the game"


# The drawing (cairo; the same for the window and for a picture)


def draw(ctx, reading, compact, hover=False):
    import cairo

    width, height = COMPACT if compact else FULL
    options = cairo.FontOptions()
    options.set_antialias(cairo.ANTIALIAS_GRAY)
    options.set_hint_style(cairo.HINT_STYLE_SLIGHT)
    ctx.set_font_options(options)

    def text(words, x, y, size, colour=INK, family=SANS, weight=500, align="left", spacing=0, alpha=1.0):
        """Words with their baseline at y. Returns their width. (cairo's own
        text calls: the Pango bridge for Python, python3-gi-cairo, is not on
        every machine.)"""
        ctx.select_font_face(family, cairo.FONT_SLANT_NORMAL,
                             cairo.FONT_WEIGHT_BOLD if weight >= 600 else cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(size)
        steps = [ctx.text_extents(letter).x_advance + spacing for letter in words] if spacing else []
        wide = sum(steps) - spacing if spacing else ctx.text_extents(words).x_advance
        left = x - wide if align == "right" else x - wide / 2 if align == "centre" else x
        ctx.set_source_rgba(*colour, alpha)
        if spacing:
            for letter, step in zip(words, steps):
                ctx.move_to(left, y)
                ctx.show_text(letter)
                left += step
        else:
            ctx.move_to(left, y)
            ctx.show_text(words)
        return wide

    def rounded(x, y, w, h, r):
        ctx.new_sub_path()
        ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        ctx.close_path()

    def bar(x, y, w, share, colour):
        rounded(x, y, w, 4, 2)
        ctx.set_source_rgba(1, 1, 1, 0.09)
        ctx.fill()
        if share is not None and share > 0:
            rounded(x, y, max(4, w * min(1.0, share)), 4, 2)
            ctx.set_source_rgba(*colour, 1)
            ctx.fill()

    def figure(value, digits=1):
        return "–" if value is None else f"{value:.{digits}f}"

    state, words = reading.state()
    # A game with no frame log: the last session's figures are not this one's.
    frames = reading.frames if state != "waiting" else None
    lamp = {"world": TEAL, "menu": AMBER, "still": AMBER}.get(state, FAINT)
    live = state in ("world", "menu")
    now = frames.now() if frames and live else None
    whole = frames.session() if frames else None

    def headline(x, y, size, gap):
        """The frame rate now; of a session that is over, its average."""
        if now:
            wide = text(figure(now[0], 0), x, y, size, weight=800)
            text("fps", x + gap + wide, y, size * 0.22 + 0.5, DIM)
        elif whole and not compact:
            wide = text(figure(whole[0], 0), x, y, size, weight=800)
            text("fps, session average", x + gap + wide, y, size * 0.22 + 0.5, DIM)
        else:
            wide = text("–", x, y - size * 0.12, size * 0.5, FAINT, weight=400)
            text("fps", x + gap + wide, y, size * 0.22 + 0.5, DIM)
    machine = reading.machine.values

    # The panel
    ctx.set_operator(cairo.OPERATOR_SOURCE)  # the corners stay clear
    ctx.set_source_rgba(0, 0, 0, 0)
    ctx.paint()
    ctx.set_operator(cairo.OPERATOR_OVER)
    rounded(0.5, 0.5, width - 1, height - 1, 14)
    ctx.set_source_rgba(0.043, 0.051, 0.075, 1)
    ctx.fill_preserve()
    ctx.set_source_rgba(1, 1, 1, 0.12)
    ctx.set_line_width(1)
    ctx.stroke()

    if compact:
        ctx.arc(20, 24, 4, 0, 2 * math.pi)
        ctx.set_source_rgba(*lamp, 1)
        ctx.fill()
        headline(34, 52, 44, 6)
        minute = frames.minute() if frames else None
        text("10% LOW", width - 18, 26, 9.5, FAINT, weight=700, align="right", spacing=1)
        text(figure(minute[1] if minute else None), width - 18, 50, 20, weight=700, align="right")
        line = []
        if now:
            line.append(f"{now[1]:.1f} ms")
        if machine.get("gpu") is not None:
            line.append(f"card {machine['gpu']}%")
        if machine.get("temp") is not None:
            line.append(f"{machine['temp']:.0f} °C")
        if machine.get("cpu") is not None:
            line.append(f"cpu {machine['cpu']:.0f}%")
        text("   ".join(line) or words, 18, 76, 11.5, DIM, family=MONO)
        return

    # Head: the state, the session
    ctx.arc(24, 26, 4, 0, 2 * math.pi)
    ctx.set_source_rgba(*lamp, 1)
    ctx.fill()
    text(words.upper(), 36, 30, 10.5, lamp if state != "waiting" else DIM, weight=700, spacing=1.3)
    if hover:
        text("×", width - 22, 32, 18, DIM, align="centre")
    elif frames:
        clock = int(frames.clock())
        text(f"{clock // 3600}:{clock % 3600 // 60:02d}:{clock % 60:02d}", width - 20, 30, 11.5, DIM, family=MONO,
             align="right")

    # The frame rate now
    headline(20, 100, 68, 8)
    text("FRAME", width - 20, 62, 9.5, FAINT, weight=700, align="right", spacing=1)
    text(f"{now[1]:.1f} ms" if now else "–", width - 20, 82, 17, weight=600, align="right")
    if now and now[3]:
        text(f"{now[3]:.0f} on screen", width - 20, 102, 12, AMBER, align="right")
    elif now:
        text(f"{now[2]:,} draws".replace(",", " "), width - 20, 102, 12, DIM, align="right")
    if frames:
        text(frames.profile, 20, 124, 11.5, DIM, family=MONO)

    # The frame times of the last half minute
    left, top, wide, high = 20, 142, width - 40, 132
    rounded(left, top, wide, high, 8)
    ctx.set_source_rgba(1, 1, 1, 0.035)
    ctx.fill()
    points = frames.graph() if frames else []
    times = sorted(ms for _, ms in points)
    ceiling = 50.0
    if times:
        ceiling = min(150.0, max(50.0, math.ceil(times[int(len(times) * 0.99) - 1 if len(times) > 1 else 0] / 25) * 25))
    for ms, label in ((1000 / 60, "60"), (1000 / 30, "30"), (50.0, "20")):
        y = top + high - high * ms / ceiling
        ctx.set_source_rgba(1, 1, 1, 0.08)
        ctx.set_line_width(1)
        ctx.move_to(left, round(y) + 0.5)
        ctx.line_to(left + wide - 26, round(y) + 0.5)
        ctx.stroke()
        text(label, left + wide - 6, max(y + 3.5, top + 11), 9.5, FAINT, family=MONO, align="right")
    if len(points) > 1:
        # One column a pixel, from its fastest frame to its slowest: thousands
        # of frames as one long line take cairo fifty times as long to stroke.
        inner = wide - 30
        columns = {}
        for before, ms in points:
            column = min(inner - 1, int(inner * before / GRAPH_SECONDS))
            low, high_, hitch = columns.get(column, (ms, ms, False))
            columns[column] = (min(low, ms), max(high_, ms), hitch or ms >= HITCH_MS)

        def level(ms):
            return top + high - (high - 6) * min(ms, ceiling) / ceiling

        ctx.save()
        rounded(left, top, wide, high, 8)
        ctx.clip()
        ctx.set_source_rgba(*TEAL, 0.16)
        for column, (low, slow, _) in columns.items():
            ctx.rectangle(left + inner - column - 1, level(slow), 1, top + high - level(slow))
        ctx.fill()
        ctx.set_source_rgba(*TEAL, 0.95)
        before_ = None
        for column in sorted(columns):
            low, slow, _ = columns[column]
            # Joined to its neighbour, so a slope stays a line and not dots.
            if before_ is not None and before_[0] == column - 1:
                low, slow = min(low, before_[2]), max(slow, before_[1])
            ctx.rectangle(left + inner - column - 1, level(slow), 1, max(1.3, level(low) - level(slow)))
            before_ = (column, columns[column][0], columns[column][1])
        ctx.fill()
        # A hitch: a mark at the foot, where it cannot be missed.
        ctx.set_source_rgba(*CORAL, 1)
        for column, (_, _, hitch) in columns.items():
            if hitch:
                ctx.rectangle(left + inner - column - 1.5, top + high - 5, 2, 5)
        ctx.fill()
        ctx.restore()
    else:
        text("No frames yet" if state != "ended" else "No frames", left + wide / 2, top + high / 2 + 4, 12, FAINT,
             align="centre")
    text("FRAME TIME, LAST 30 S", left, top + high + 16, 9.5, FAINT, weight=700, spacing=1)
    text(f"up to {ceiling:.0f} ms", left + wide, top + high + 16, 9.5, FAINT, family=MONO, align="right")

    # The last minute and the session
    minute = frames.minute() if frames else None
    top = 316
    columns = (width - 196, width - 108, width - 20)
    for x, label in zip(columns, ("AVERAGE", "10% LOW", "1% LOW")):
        text(label, x, top, 9.5, FAINT, weight=700, align="right", spacing=1)
    for row, (label, values) in enumerate((("Last minute", minute), ("Session", whole))):
        y = top + 26 + 26 * row
        text(label, 20, y, 13, DIM)
        for x, index in zip(columns, range(3)):
            text(figure(values[index] if values else None), x, y, 16, weight=700 if index == 0 else 600,
                 align="right")
    y = top + 78
    ctx.set_source_rgba(1, 1, 1, 0.08)
    ctx.rectangle(20, y - 16.5, width - 40, 1)
    ctx.fill()
    text("Hitches of 50 ms or more", 20, y + 6, 12, DIM)
    text(f"{whole[3]:.1f} a minute" if whole else "–", width - 20, y + 6, 12.5, weight=600, align="right")
    text("In the world", 20, y + 28, 12, DIM)
    text(f"{whole[4]:.1f} min" if whole else "–", width - 20, y + 28, 12.5, weight=600, align="right")

    # The machine
    top = 446
    ctx.set_source_rgba(1, 1, 1, 0.08)
    ctx.rectangle(20, top - 14.5, width - 40, 1)
    ctx.fill()
    half = (width - 40 - 20) / 2
    cells = (
        ("CARD", None if machine.get("gpu") is None else f"{machine['gpu']}%",
         None if machine.get("gpu") is None else machine["gpu"] / 100, TEAL,
         "  ".join(part for part in (
             None if machine.get("temp") is None else f"{machine['temp']:.0f} °C",
             None if machine.get("watts") is None else f"{machine['watts']:.0f} W") if part)),
        ("PROCESSOR", None if machine.get("cpu") is None else f"{machine['cpu']:.0f}%",
         None if machine.get("cpu") is None else machine["cpu"] / 100, AMBER, ""),
        ("CARD MEMORY", None if "vram" not in machine else f"{machine['vram'][0]:.1f} GB",
         None if "vram" not in machine else machine["vram"][0] / machine["vram"][1], TEAL,
         "" if "vram" not in machine else f"of {machine['vram'][1]:.0f}"),
        ("MEMORY", None if "ram" not in machine else f"{machine['ram'][0]:.1f} GB",
         None if "ram" not in machine else machine["ram"][0] / machine["ram"][1], AMBER,
         "" if "ram" not in machine else f"of {machine['ram'][1]:.0f}"),
    )
    for index, (label, value, share, colour, extra) in enumerate(cells):
        x = 20 + (half + 20) * (index % 2)
        y = top + 46 * (index // 2)
        text(label, x, y + 4, 9.5, FAINT, weight=700, spacing=1)
        if extra:
            text(extra, x + half, y + 4, 10.5, FAINT, family=MONO, align="right")
        text(value or "–", x, y + 24, 15, weight=700)
        bar(x + 78, y + 15, half - 78, share, colour)


def picture(reading, compact, scale, hover=False):
    """The panel as a cairo picture."""
    import cairo

    width, height = COMPACT if compact else FULL
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, round(width * scale), round(height * scale))
    ctx = cairo.Context(surface)
    ctx.scale(scale, scale)
    draw(ctx, reading, compact, hover)
    surface.flush()
    return surface


# The window


def only_one():
    """The lock of the one stats window, or None when another holds it."""
    import fcntl

    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    lock = open(LOCK, "a+", encoding="ascii")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return None
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    return lock


def load_place():
    try:
        with open(PLACE, encoding="utf-8") as saved:
            place = json.load(saved)
        return place if isinstance(place, dict) else {}
    except (OSError, ValueError):
        return {}


def window(args):
    # An X window: it can put itself on a screen and stay on top (see the top).
    if os.environ.get("DISPLAY"):
        os.environ.setdefault("GDK_BACKEND", "x11")
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

    lock = only_one()
    if lock is None:
        print("stats: a stats window is already open", file=sys.stderr)
        return 0
    place = load_place()
    reading = Reading(args.session)
    state = {
        "compact": bool(args.compact or place.get("compact")),
        "scale": place.get("scale") if place.get("scale") in SIZES else 1.0,
        "above": place.get("above", True) is not False,
        "hover": False,
        "saved": None,
        "gone": 0,
    }

    names = brand()
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL, title=names["name"] + " stats")
    win.set_wmclass(names["command"] + "-stats", names["id"])
    win.set_decorated(False)
    win.set_resizable(False)
    win.set_app_paintable(True)
    # The game keeps the keyboard and the pad: this window never takes them.
    win.set_accept_focus(False)
    win.set_focus_on_map(False)
    # Nor a place in Alt+Tab, between the game and the desktop.
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_icon_name(names["id"])
    visual = win.get_screen().get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    # Clear behind the picture, for its round corners.
    clear = Gtk.CssProvider()
    clear.load_from_data(b"window { background: transparent; }")
    win.get_style_context().add_provider(clear, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    shown = Gtk.Image()
    win.add(shown)
    win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)

    def size():
        width, height = COMPACT if state["compact"] else FULL
        return round(width * state["scale"]), round(height * state["scale"])

    def screens():
        display = Gdk.Display.get_default()
        return [display.get_monitor(index) for index in range(display.get_n_monitors())]

    def corner(monitor):
        area_ = monitor.get_geometry()
        width, _ = size()
        return max(area_.x, area_.x + area_.width - width - 28), area_.y + 28

    def second_screen():
        monitors = screens()
        others = [monitor for monitor in monitors if not monitor.is_primary()]
        return (others or monitors)[0]

    def on_a_screen(x, y):
        width, height = size()
        for monitor in screens():
            area_ = monitor.get_geometry()
            if area_.x - width + 40 <= x <= area_.x + area_.width - 40 and area_.y <= y <= area_.y + area_.height - 40:
                return True
        return False

    def paint():
        # cairo keeps blue, green, red, alpha; a pixbuf wants red, green, blue, alpha.
        surface = picture(reading, state["compact"], state["scale"], state["hover"])
        pixels = bytearray(surface.get_data())
        pixels[0::4], pixels[2::4] = pixels[2::4], pixels[0::4]
        shown.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(bytes(pixels)), GdkPixbuf.Colorspace.RGB, True, 8, surface.get_width(),
            surface.get_height(), surface.get_stride()))

    def fit():
        width, height = size()
        paint()
        win.resize(width, height)

    def remember():
        if args.report:
            return   # a check leaves the saved place alone
        x, y = win.get_position()
        now = {"x": x, "y": y, "compact": state["compact"], "scale": state["scale"], "above": state["above"]}
        if now != state["saved"]:
            state["saved"] = now
            try:
                os.makedirs(os.path.dirname(PLACE), exist_ok=True)
                with open(PLACE + ".tmp", "w", encoding="utf-8") as out:
                    json.dump(now, out)
                os.replace(PLACE + ".tmp", PLACE)
            except OSError:
                pass

    def tick():
        reading.tick()
        paint()
        if win.get_mapped():
            remember()
        if args.with_game and reading.saw_game and not reading.game:
            # A few looks without the game, not one: it restarts between a warm-up and the run.
            state["gone"] += 1
            if state["gone"] > 12:
                Gtk.main_quit()
                return False
        else:
            state["gone"] = 0
        return True

    def toggle(name):
        def act(item):
            state[name] = item.get_active()
            if name == "above":
                win.set_keep_above(state["above"])
            fit()
        return act

    def resize_to(scale):
        def act(item):
            if item.get_active():
                state["scale"] = scale
                fit()
        return act

    def other_screen(_item):
        monitors = screens()
        x, y = win.get_position()
        here = Gdk.Display.get_default().get_monitor_at_point(x + 20, y + 20)
        index = next((i for i, monitor in enumerate(monitors) if monitor == here), 0)
        win.move(*corner(monitors[(index + 1) % len(monitors)]))

    def menu(event):
        items = Gtk.Menu()
        compact = Gtk.CheckMenuItem(label="Compact")
        compact.set_active(state["compact"])
        compact.connect("toggled", toggle("compact"))
        items.append(compact)
        above = Gtk.CheckMenuItem(label="Always on top")
        above.set_active(state["above"])
        above.connect("toggled", toggle("above"))
        items.append(above)
        sizes = Gtk.MenuItem(label="Size")
        choices = Gtk.Menu()
        group = None
        for scale in SIZES:
            choice = Gtk.RadioMenuItem(label=f"{scale:.0%}", group=group)
            group = group or choice
            choice.set_active(scale == state["scale"])
            choice.connect("toggled", resize_to(scale))
            choices.append(choice)
        sizes.set_submenu(choices)
        items.append(sizes)
        if len(screens()) > 1:
            move = Gtk.MenuItem(label="Move to the other screen")
            move.connect("activate", other_screen)
            items.append(move)
        items.append(Gtk.SeparatorMenuItem())
        close = Gtk.MenuItem(label="Close")
        close.connect("activate", lambda *_: Gtk.main_quit())
        items.append(close)
        items.show_all()
        items.popup_at_pointer(event)

    def pressed(_widget, event):
        width, _ = size()
        if event.button == 3:
            menu(event)
        elif event.button == 1:
            if not state["compact"] and event.x >= width - 40 * state["scale"] and event.y <= 44 * state["scale"]:
                Gtk.main_quit()
            elif event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
                state["compact"] = not state["compact"]
                fit()
            else:
                win.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return True

    def hovered(inside):
        def act(*_):
            state["hover"] = inside
            paint()
            return False
        return act

    win.connect("button-press-event", pressed)
    win.connect("enter-notify-event", hovered(True))
    win.connect("leave-notify-event", hovered(False))
    win.connect("destroy", lambda *_: Gtk.main_quit())
    # Closed from the launcher: leave as from the menu, the place saved.
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, lambda *_: (Gtk.main_quit(), False)[1])

    reading.tick()
    fit()
    x, y = place.get("x"), place.get("y")
    if not (isinstance(x, int) and isinstance(y, int) and on_a_screen(x, y)):
        x, y = corner(second_screen())
    win.move(x, y)
    win.set_keep_above(state["above"])
    win.stick()
    win.show_all()
    # Asked again once shown: a window manager may place a new window itself.
    GLib.idle_add(lambda: (win.move(x, y), False)[1])
    if args.report:
        def report():
            got = win.get_position()
            flags = win.get_window().get_state()
            monitor = Gdk.Display.get_default().get_monitor_at_point(got[0] + 20, got[1] + 20)
            print(json.dumps({"asked": [x, y], "got": list(got), "screen": monitor.get_model(),
                              "primary": monitor.is_primary(), "above": bool(flags & Gdk.WindowState.ABOVE),
                              "focused": win.is_active()}), flush=True)
            Gtk.main_quit()
            return False
        GLib.timeout_add(int(args.report * 1000), report)
    GLib.timeout_add(500, tick)
    Gtk.main()
    if win.get_mapped():
        remember()
    return 0


def main():
    parser = argparse.ArgumentParser(description="The stats window.")
    parser.add_argument("--with-game", action="store_true", help="close when the game does")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--session", metavar="DIR")
    parser.add_argument("--snapshot", metavar="FILE")
    parser.add_argument("--scale", type=float, default=1.0, help="for --snapshot")
    parser.add_argument("--report", type=float, metavar="SECONDS",
                        help="open, print where the window landed after SECONDS, and close (a check)")
    args = parser.parse_args()
    if args.snapshot:
        reading = Reading(args.session)
        reading.tick()
        time.sleep(0.3)   # two looks at the processor's times make one load figure
        reading.tick()
        picture(reading, args.compact, args.scale).write_to_png(args.snapshot)
        return 0
    return window(args)


if __name__ == "__main__":
    sys.exit(main())
