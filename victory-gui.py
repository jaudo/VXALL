#!/usr/bin/env python3
"""A small window to pick how the game starts, in place of remembering the
launcher scripts and their variables.

    ./victory-gui.py              the window
    ./victory-gui.py --list       print the command of the main choices
    ./victory-gui.py --check      check the command of every combination (no window)

It only chooses one of the launcher scripts beside it and the variables in
front of it; the command it will run is shown at the bottom of the window.
The launcher app (app.py in the launcher's folder) is another window over the same choices: it
asks describe() here and never makes a command of its own.
It opens on the starred build (./coast-main.sh) until another play is made.
Plays of the coasting and upstream builds are sessions with their frame rate
(victory-session.sh): shown when the game closes, listed by "Sessions...".
"""

import itertools
import json
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
LAST = os.path.join(HERE, "victory-data", "gui-last.json")
SESSIONS = os.path.join(HERE, "victory-data", "sessions")
TABLE = os.path.join(SESSIONS, "sessions.tsv")
EXE = os.path.join("target", "x86_64-pc-windows-msvc", "fast", "victory.exe")

# key, launcher script, label, note, source tree (for its exe and commit)
BUILDS = [
    ("main", "coast-main.sh", "\u2605 Upstream VIctory-xmem cd811c1 + faces fix, call audio",
     "The one to play: 35 fps at 1080p on an RX 7900 XTX (bench, Series X, ray tracing off), faces right. "
     "With upstream's fix for silent phone callers (b69806a; not heard on this build yet). No frame generation.",
     "coasting/main"),
    ("next", "coast-next.sh", "Upstream VIctory-xmem, latest (8bf4878)",
     "Upstream's main of 2026-12-05, 416 commits past 37bb30f: AMD frame generation with FSR 4 (the HUD and "
     "black bars kept with it), FSR 4 to the output size, the page mover no longer stalls the game, card "
     "memory read by copies, BC7 textures read right, ray tracing fixes, particle light bounded indoors, "
     "phone camera photos; since 241c79e detail presets, glass fixes, a frame cap, DualSense and DualShock 4, "
     "the PC keyboard layout; since 842767a FSR 4's shade brightness on RX 7000 (two switches), less gray texture "
     "flicker, HDR10 output, shorter shader memory loads. Its own driver, vkd3d-proton and caches. On d044248, earlier: "
     "Series X 34 fps at 1080p (bench, as the starred one); FSR 4 to 1440p with frame generation 25 fps "
     "rendered (bench).",
     "coasting/next"),
    ("hwrt", "coast-hwrt.sh", "Upstream VIctory-xmem 37bb30f",
     "17 commits past the starred one: ray tracing's node test by the card itself, callers audible on the phone "
     "(heard here), upstream's own faces fix (not checked here yet). Its own driver, vkd3d-proton and caches. "
     "A graphic error was seen in play here; its first minutes hitch more while memory moves to the card. "
     "Not benched here yet.",
     "coasting/hwrt"),
    ("coast", "coast-fg.sh", "coasting + FSR 4 / frame generation",
     "The one with frame generation (Series S, FSR 4 quality): 35 fps rendered. With the starred build's faces "
     "fix and upstream's fix for silent phone callers (neither seen or heard on this build yet).",
     "coasting/fg"),
    ("upstream", "coast-upstream.sh", "Upstream VIctory-xmem, as its author runs it",
     "Series X, the game's own upscaler at 2/3: 39 fps (bench), some draws dropped.",
     "coasting/upstream"),
    ("latest", "coast-latest.sh", "Upstream VIctory-xmem 109cdb5, two commits before the starred one",
     "Series X: 32 fps at 1080p (bench, ray tracing off). Without the faces fix.",
     "coasting/latest"),
]
# The builds this file knows. BUILDS is the list the windows show: those of
# them that are here (tree and launcher) and not hidden, then the added ones.
BUILTIN = list(BUILDS)
SCRIPTS = {key: script for key, script, *_ in BUILDS}
TREES = {key: tree for key, *_, tree in BUILDS}
# The starred build: the one the window opens on.
STARRED = "main"
# Builds added from a folder (victory-data/launcher/builds.json): a tree of
# the upstream VIctory-xmem kind, started like the starred build with its own
# tree, caches and session name. Key "add-<name>", tree coasting/<name> (a
# link to the folder when the folder is somewhere else).
USER_BUILDS = os.path.join(HERE, "victory-data", "launcher", "builds.json")
ADDED = {}
HIDDEN = set()
LIKE = "main"
# What a tree of that kind may lack: the option, and the switch its source reads for it.
SWITCHES = {"fsr4": "VICTORY_FSR_4K", "fullscreen": "VICTORY_FULLSCREEN", "scale": "VICTORY_RENDER_SCALE",
            "rt": "VICTORY_BVH_BUILDER"}
FACTS = {}


def kind(build):
    """The built-in build an added one behaves as; a built-in one, itself."""
    return LIKE if build in ADDED else build


def here(build):
    """A built-in build's tree and launcher are in this folder."""
    return os.path.isdir(os.path.join(HERE, TREES[build])) and os.access(os.path.join(HERE, SCRIPTS[build] or ""), os.X_OK)


def list_builds():
    """Fills BUILDS from the built-in ones and ADDED."""
    for key in list(SCRIPTS):
        if key.startswith("add-"):
            del SCRIPTS[key], TREES[key]
    shown = [row for row in BUILTIN if row[0] == STARRED or (row[0] not in HIDDEN and here(row[0]))]
    for key, one in ADDED.items():
        SCRIPTS[key], TREES[key] = SCRIPTS[LIKE], os.path.join("coasting", one["name"])
        shown.append((key, SCRIPTS[key], one["title"], one["note"], TREES[key]))
    BUILDS[:] = shown
    FACTS.clear()


def load_builds(path=None):
    """Reads the added and hidden builds (what is not as it should be is left out)."""
    ADDED.clear()
    HIDDEN.clear()
    try:
        with open(path or USER_BUILDS, encoding="utf-8") as file:
            saved = json.load(file)
    except (OSError, ValueError):
        saved = {}
    if isinstance(saved, dict):
        for one in saved.get("added") or []:
            if (isinstance(one, dict) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,39}", str(one.get("name") or ""))
                    and isinstance(one.get("folder"), str) and "add-" + one["name"] not in ADDED):
                ADDED["add-" + one["name"]] = {
                    "name": one["name"], "folder": one["folder"],
                    "title": str(one.get("title") or one["name"])[:80], "note": str(one.get("note") or "")[:200],
                    "has": [key for key in SWITCHES if key in (one.get("has") or [])],
                    "build": "release" if one.get("build") == "release" else "fast"}
        HIDDEN.update(key for key in saved.get("hidden") or [] if key in SCRIPTS and key != STARRED)
    list_builds()


def save_builds(path=None):
    path = path or USER_BUILDS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as file:
        json.dump({"added": list(ADDED.values()), "hidden": sorted(HIDDEN)}, file, indent=1)
    os.replace(path + ".new", path)


def inspect_tree(folder):
    """What a folder is as a build: (problem or None, {"has", "build", "built"})."""
    if not os.path.isfile(os.path.join(folder, "Cargo.toml")) or not os.path.isdir(os.path.join(folder, "apps", "victory")):
        return "Not a VIctory tree: no Cargo.toml with apps/victory in that folder.", None
    seen = set()
    for top in ("apps", "crates"):
        for where, folders, files in os.walk(os.path.join(folder, top)):
            folders[:] = [name for name in folders if name not in ("target", ".git")]
            for name in files:
                if name.endswith(".rs") and len(seen) < len(SWITCHES):
                    try:
                        with open(os.path.join(where, name), encoding="utf-8", errors="replace") as file:
                            text = file.read()
                    except OSError:
                        continue
                    seen.update(key for key, switch in SWITCHES.items() if switch in text)
    built = [name for name in ("fast", "release")
             if os.path.isfile(os.path.join(folder, EXE.replace(os.sep + "fast" + os.sep, os.sep + name + os.sep)))]
    return None, {"has": [key for key in SWITCHES if key in seen], "build": built[0] if built else "fast",
                  "built": bool(built)}


def add_build(folder, title=None, save=True):
    """Adds the tree in a folder as a build; its key. ValueError says why not.
    Without save nothing is written: no list file, no link."""
    folder = os.path.realpath(os.path.expanduser(str(folder or "").strip()))
    problem, found = inspect_tree(folder)
    if problem:
        raise ValueError(problem)
    for key, *_, tree in BUILTIN:
        if os.path.realpath(os.path.join(HERE, tree)) == folder:
            if key in HIDDEN:
                HIDDEN.discard(key)
                list_builds()
                if save:
                    save_builds()
                return key
            raise ValueError(f"That folder is already in the list ({tree}).")
    for key, one in ADDED.items():
        if os.path.realpath(one["folder"]) == folder:
            raise ValueError(f"That folder is already in the list ({one['title']}).")
    trees = os.path.join(HERE, "coasting")
    if os.path.dirname(folder) == os.path.realpath(trees):
        name, link = os.path.basename(folder), None
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,39}", name) or "add-" + name in ADDED:
            raise ValueError("A tree inside coasting/ needs a short name of its own in small letters, digits, . _ -")
    else:
        base = re.sub(r"[^a-z0-9._-]+", "-", os.path.basename(folder).lower()).strip("-._")[:32] or "tree"
        name, count = base, 1
        while os.path.lexists(os.path.join(trees, name)) or "add-" + name in ADDED:
            count += 1
            name = f"{base}-{count}"
        link = os.path.join(trees, name)
    if save and link:
        os.makedirs(trees, exist_ok=True)
        os.symlink(folder, link)
    ADDED["add-" + name] = {"name": name, "folder": folder, "title": (title or "").strip()[:80] or os.path.basename(folder),
                            "note": "Added from " + folder, "has": found["has"], "build": found["build"]}
    list_builds()
    if save:
        save_builds()
    return "add-" + name


def remove_build(key, save=True):
    """Takes a build off the list: an added one is forgotten (its folder stays,
    the link made for it goes), a built-in one is hidden."""
    if key == STARRED:
        raise ValueError("The starred build stays in the list.")
    if key in ADDED:
        one = ADDED.pop(key)
        link = os.path.join(HERE, "coasting", one["name"])
        if save and os.path.islink(link):
            os.unlink(link)
    elif key in SCRIPTS:
        HIDDEN.add(key)
    else:
        raise ValueError("No such build.")
    list_builds()
    if save:
        save_builds()


def restore_builds(save=True):
    """Shows the hidden built-in builds again."""
    HIDDEN.clear()
    list_builds()
    if save:
        save_builds()


load_builds()
# The newest upstream trees: ray tracing as a setting (COAST_RT), FSR 4 only
# to 3840x2160 on Series X (VICTORY_FSR_4K), no frame generation.
XMEM = ("latest", "main", "hwrt", "next")
# Those of them whose FSR 4 goes to the output size (06c5657) and has frame
# generation beside it (b76f277, VICTORY_FIDELITYFX_FRAMEGEN).
FSR_ANY_SIZE = ("next",)
# Those of them with upstream's settings of 842767a (2026-12-03): detail
# presets and the RAGE 9 engine switches, the dust light bound, the glass
# fixes, a frame cap, frame generation without the proxy swap chain, Sony
# pads, rumble, the PC keyboard layout and skipping the intro. The game
# program reads each of them (upstream's run.sh only sources the preset).
NEWER = ("next",)
# Detail presets: the tree's presets/<name>.conf, less what the window's own
# rows set (the upscaler, FSR's quality and ray tracing).
DETAILS = [("own", "Game's own"), ("potato", "Potato"), ("low", "Low"), ("medium", "Medium"), ("high", "High"),
           ("ultra", "Ultra")]
PRESET_SKIP = ("VICTORY_FSR_4K", "VICTORY_BVH_BUILDER")
# The dust and particle light indoors, as a multiple of the light around (6fdd5b3; 1 by default).
DUSTS = [("0", "Game's own"), ("0.5", "0.5×"), ("1", "1×"), ("2", "2×"), ("4", "4×")]
# VICTORY_FRAME_INTERVAL_MS
FPS_CAPS = [("own", "Game's own"), ("30", "30"), ("60", "60"), ("none", "No cap")]
FPS_CAP_MS = {"30": "33.333", "60": "16.667", "none": "0"}
PADS = [("xbox", "Xbox or other"), ("dualsense", "DualSense"), ("dualshock", "DualShock 4")]
# A Sony pad's motors: VICTORY_RUMBLE_GAIN (2 by default), off: VICTORY_DUALSENSE_RUMBLE=0.
RUMBLES = [("off", "Off"), ("1", "Light"), ("2", "Normal"), ("4", "Strong")]
# The three glass fixes together (all shader translation switches: another
# set of translated shaders and pipelines the first time).
GLASS_ENV = {"VICTORY_GLASS_DITHER_OFF": "1", "VICTORY_GLASS_DIRT_OPACITY": "0.4", "VICTORY_KILL_CONTINUE": "1"}
# What a shader translation switch costs the first time (a set of translated
# shaders and prepared pipelines of its own: ~1 min and ~6 min here, 8.5 GB).
TRANSLATE_AGAIN = ("The first start with it translates the shaders and prepares the pipelines again: "
                   "several minutes more and about 8 GB.")
# Those of them with upstream's settings of 8bf4878 (2026-12-05): FSR 4's
# shade on RX 7000 (d08a2f5, 66ca20c), the size of Series X's streaming heap
# (48c465c) and four experimental switches (0e8e798, 294219a, e09d42e,
# 34b9685). Not its HDR10 (f3520eb): that needs the game shown through
# gamescope with HDR on, which this launch chain does not do, and the
# title would render HDR for an SDR screen.
NEWEST = ("next",)
# FSR 4's INT8 build (RX 7000) darkens the shade: the upscaler without its
# own exposure brings 80-90% of it back, a pre-exposure of 0.25 beside that
# the rest. The title's own upscaling only, not frame generation.
FSR_SHADES = [("own", "Game's own"), ("brighter", "Brighter"), ("level", "As without FSR")]
FSR_SHADE_ENV = {"own": {}, "brighter": {"VICTORY_FSR_AUTO_EXPOSURE": "0"},
                 "level": {"VICTORY_FSR_AUTO_EXPOSURE": "0", "VICTORY_FSR_PRE_EXPOSURE": "0.25"}}
# VICTORY_TILE_HEAP_MB: Series X's streaming heap, the title's 6236 MiB; 3977 is Series S's.
TILE_HEAPS = [("own", "Game's own"), ("5500", "5500 MiB"), ("5000", "5000 MiB"), ("4500", "4500 MiB"),
              ("3977", "3977 MiB")]
# VICTORY_RECORD_PLACES. It and VICTORY_RECORD_RANGES are shader translation switches.
RECORD_PLACES = [("off", "Off"), ("1", "Textures"), ("2", "Textures and typed buffers")]
EXPERIMENTS = {"keep_cmd": "VICTORY_KEEP_HOST_BUFFERS", "one_call": "VICTORY_PARTS_ONE_CALL",
               "rec_ranges": "VICTORY_RECORD_RANGES"}
_PRESET_FILES = {}


def detail_env(build, name):
    """The variables of a detail preset in a build's tree (empty: none, or no such file)."""
    path = os.path.join(HERE, TREES[build], "presets", name + ".conf")
    if path not in _PRESET_FILES:
        env = {}
        try:
            with open(path, encoding="utf-8") as file:
                for line in file:
                    m = re.fullmatch(r"\s*(VICTORY_[A-Z0-9_]+)=(\S*)\s*", line)
                    if m and m.group(1) not in PRESET_SKIP:
                        env[m.group(1)] = m.group(2)
        except OSError:
            pass
        _PRESET_FILES[path] = env
    return dict(_PRESET_FILES[path])


# Those of them with borderless full screen (it came with fe13f18, after the "latest" tree).
FULLSCREEN = ("main", "hwrt", "next")
# The builds that play through victory-play-coasting.sh (sessions, prepared pipelines).
COASTING = ("coast", "upstream") + XMEM
# Those of them where preparing pipelines at start is a setting (the newest always does).
PREPARE = ("coast", "upstream")
# The sizes the title has a display mode for (victory-loader resolution.rs).
OUTPUTS = ["1280x720", "1664x936", "1920x1080", "2560x1440", "3840x2160"]
OUTPUT_NAMES = [("1280x720", "720p"), ("1664x936", "936p"), ("1920x1080", "1080p"), ("2560x1440", "1440p"),
                ("3840x2160", "4K")]
UPSCALERS = [
    ("fsr4", "AMD FSR 4.1.2"),
    ("fsr3", "AMD FSR 3.1.6"),
    ("own", "The game's own"),
]
PRESETS = [
    ("quality", "Quality (2/3)"),
    ("balanced", "Balanced (1/1.7)"),
    ("performance", "Performance (1/2)"),
]
PRESET_SCALE = {"quality": 2 / 3, "balanced": 1 / 1.7, "performance": 0.5}
# FiveNine's tree takes FSR's render scale as a number.
FFX_SCALES = {"quality": "0.6667", "balanced": "0.5882", "performance": "0.5"}
# The game's own upscaler on Series X (VICTORY_RENDER_SCALE, 0.5 to 1.0).
SCALES = [
    ("default", "Build's default"),
    ("1.0", "1.0 (native)"),
    ("0.6667", "2/3"),
    ("0.5", "1/2"),
]
PANELS = [
    ("default", "Build's default"),
    ("full", "Show"),
    ("compact", "Compact"),
    ("off", "Hide"),
]
PANEL_ENV = {"full": "1", "compact": "compact", "off": "0"}
CONSOLES = [
    ("series-x", "Series X (more detail)"),
    ("series-s", "Series S (lighter)"),
]
# The builds with a choice of console, and their default.
CONSOLE_CHOICE = {"main": "series-x", "hwrt": "series-x", "next": "series-x", "coast": "series-s", "upstream": "series-x",
                  "latest": "series-x", "rt": "series-x"}
# The ray tracing box is a setting of its own in each build that has one: on
# unless turned off in FiveNine's, off unless turned on in the upstream trees.
RT_VAR = {"rt": "rt", "latest": "rt_latest", "main": "rt_main", "hwrt": "rt_hwrt", "next": "rt_next"}
DEFAULTS = {"build": STARRED, "output": "1920x1080", "upscaler": "fsr4", "upscaler_xmem": "own",
            "preset": "quality", "scale": "default", "framegen": True, "rt": True, "rt_latest": False,
            "rt_main": False, "rt_hwrt": False, "rt_next": False, "consoles": dict(CONSOLE_CHOICE),
            "panel": "default", "mouse": False, "fullscreen": False, "prepare": True, "session": True,
            "detail": "own", "dust": "1", "glass": False, "fps_cap": "own", "fg_direct": False, "pad": "xbox",
            "rumble": "2", "kbm_pc": False, "skip_intro": False, "nosam": True, "fsr_shade": "own",
            "tile_heap": "own", "keep_cmd": False, "one_call": False, "rec_ranges": False, "rec_places": "off"}
# victory-session.sh's sessions.tsv
SESSION_COLS = ["session", "profile", "world_min", "low1", "low10", "avg", "median", "top10", "hitches_min",
                "screen_low10", "screen_avg", "screen_median", "screen_top10", "draws", "errors"]
SESSION_HEAD = ["Session", "Profile", "Minutes", "1% low", "10% low", "Avg", "Median", "Top 10%", ">50ms/min",
                "Screen 10% low", "Screen avg", "Screen median", "Screen top 10%", "Draws", "Errors"]


def upscaler_var(build):
    """The upscaler choice a build reads: the upstream trees have their own
    (the game's own unless FSR 4 to 4K is asked for)."""
    return "upscaler_xmem" if build in XMEM else "upscaler"


def options(choice):
    """What the build of a choice offers: the console it runs, its upscalers,
    the upscaler it will use, and which of the other options apply."""
    build = kind(choice["build"])
    lacks = set(SWITCHES) - set(ADDED[choice["build"]]["has"]) if choice["build"] in ADDED else set()
    if build in CONSOLE_CHOICE:
        console = choice["consoles"].get(build, CONSOLE_CHOICE[build])
    else:
        console = "series-x"
    if build == "coast":
        # Its FSR 4 replaces the title's Series S upscaler.
        upscalers = ["fsr4", "own"] if console == "series-s" else ["own"]
    elif build == "rt":
        upscalers = ["fsr4", "fsr3", "own"]
    elif build in XMEM:
        # Its FSR 4 is the PC library in place of the title's Series X one, to 4K.
        upscalers = ["own", "fsr4"] if console == "series-x" and "fsr4" not in lacks else ["own"]
    else:
        upscalers = ["own"]
    asked = choice[upscaler_var(build)]
    upscaler = asked if asked in upscalers else upscalers[0]
    fsr_4k = build in XMEM and upscaler == "fsr4" and build not in FSR_ANY_SIZE
    if build == "coast":
        # It reads what the title gives its Series S upscaler.
        framegen = console == "series-s"
    elif build == "rt":
        # FiveNine's frame generation runs only with its PC upscaler.
        framegen = upscaler != "own"
    elif build in FSR_ANY_SIZE:
        # Upstream's frame generation runs on FSR 4's frames.
        framegen = upscaler == "fsr4" and "framegen" not in lacks
    else:
        framegen = False
    return {
        "console": console,
        "console_choice": build in CONSOLE_CHOICE,
        "output": "3840x2160" if fsr_4k else choice["output"],
        "output_choice": not fsr_4k,
        "upscalers": upscalers,
        "upscaler": upscaler,
        "preset": upscaler != "own",
        "scale": upscaler == "own" and console == "series-x" and "scale" not in lacks,
        "framegen": framegen,
        "rt": build in RT_VAR and "rt" not in lacks,
        "mouse": build == "coast",
        "fullscreen": build in FULLSCREEN and "fullscreen" not in lacks,
        "prepare": build in PREPARE,
        "session": build in COASTING,
        # victory-play-coasting.sh's RADV_PERFTEST=nosam for the trees with upstream's settings.
        "nosam": build in XMEM,
        "detail": build in NEWER,
        "dust": build in NEWER,
        "glass": build in NEWER,
        "fps_cap": build in NEWER,
        "fg_direct": build in NEWER and framegen,
        "pad": build in NEWER,
        "rumble": build in NEWER and choice["pad"] != "xbox",
        "kbm_pc": build in NEWER,
        "skip_intro": build in NEWER,
        "fsr_shade": build in NEWEST and upscaler == "fsr4",
        "tile_heap": build in NEWEST and console == "series-x",
        "keep_cmd": build in NEWEST,
        "one_call": build in NEWEST,
        "rec_ranges": build in NEWEST,
        "rec_places": build in NEWEST,
    }


def render_size(choice, offered=None):
    """The size the game renders at, and what takes it to the output."""
    offered = offered or options(choice)
    output = offered["output"]
    width, height = (int(n) for n in output.split("x"))
    if offered["preset"]:
        scale = PRESET_SCALE[choice["preset"]]
        how = dict(UPSCALERS)[offered["upscaler"]] + " " + choice["preset"]
    elif offered["console"] == "series-s":
        scale, how = 2 / 3, "the game's Series S upscaler (FidelityFX)"
    elif offered["scale"] and choice["scale"] != "default":
        scale, how = float(choice["scale"]), "the game's own upscaler"
    else:
        # coasting leaves the title's 2/3; run-victory.sh sets 1.0.
        scale, how = (2 / 3 if kind(choice["build"]) in COASTING else 1.0), "the game's own upscaler"
    return f"{int(width * scale + 1e-6)}x{int(height * scale + 1e-6)}", how


def rendered(choice, offered=None):
    """The same, as a line."""
    offered = offered or options(choice)
    output = offered["output"]
    size, how = render_size(choice, offered)
    if size == output:
        return f"Renders {size}, native"
    return f"Renders {size}, {how} to {output}"


def remarks(choice, offered=None):
    """What to know about a choice that its options do not say."""
    offered = offered or options(choice)
    build = choice["build"]
    said = []
    if build in FSR_ANY_SIZE:
        if offered["upscaler"] != "fsr4":
            said.append("Frame generation needs FSR 4 in this build.")
        elif offered["console"] != "series-x":
            said.append("FSR 4 needs Series X here.")
        if offered["upscaler"] == "fsr4":
            said.append("FSR 4 to 1440p with frame generation: 25 fps rendered (bench, d044248).")
        if choice[RT_VAR[build]]:
            said.append("Ray tracing: " + rt_cost(build))
    elif build in XMEM:
        said.append("No frame generation in this build" + elsewhere() + ".")
        if offered["upscaler"] == "fsr4":
            said.append("Its FSR 4 goes to 3840x2160 only, shown fitted to the screen; not tried on this machine yet.")
        elif offered["console"] != "series-x":
            said.append("FSR 4 needs Series X here.")
        if choice[RT_VAR[build]]:
            said.append("Ray tracing: " + rt_cost(build))
    return " ".join(said)


# 3-minute bench at 1080p, the build's own settings: rendered fps without and
# with ray tracing (None: not benched).
BENCH = {"main": (35, 24), "latest": (32, 31), "coast": (35, None), "upstream": (39, None)}
# Settings of the upstream trees that no run on this machine has used yet.
UNTRIED = "Not tried on this machine yet"


def rt_cost(build):
    """What ray tracing costs in a build, from its bench."""
    off, on = BENCH.get(build, (None, None))
    if not on:
        return "not benched on this machine yet."
    return f"{on} fps against {off} in the bench (1080p)."


def elsewhere():
    """Where frame generation is, when that build is one of those listed."""
    for key, _script, label, *_ in BUILDS:
        if key == "coast":
            return f' (it is in "{label}")'
    return ""


def expected(choice, offered=None):
    """The bench's frame rate for a choice, or None when the bench did not
    run with its settings (another output size, console, upscaler or scale)."""
    offered = offered or options(choice)
    build = choice["build"]
    if build not in BENCH:
        return None
    rt_on = build in XMEM and choice[RT_VAR[build]]
    fps = BENCH[build][1 if rt_on else 0]
    own = (offered["output"] == "1920x1080"
           and offered["console"] == CONSOLE_CHOICE.get(build, offered["console"])
           and offered["upscaler"] == options({**DEFAULTS, "build": build, "consoles": dict(CONSOLE_CHOICE)})["upscaler"]
           and (not offered["preset"] or choice["preset"] == "quality")
           and (not offered["scale"] or choice["scale"] == "default")
           and (not offered["framegen"] or choice["framegen"]))
    if fps is None or not own:
        return None
    return fps


def reasons(choice, offered=None):
    """Why each option the build of a choice does not offer is greyed."""
    offered = offered or options(choice)
    build = kind(choice["build"])
    added = choice["build"] in ADDED
    console = "Series S" if offered["console"] == "series-s" else "Series X"
    why = {}
    if not offered["output_choice"]:
        why["output"] = "FSR 4 in this build goes to 3840x2160 only."
    if not offered["console_choice"]:
        why["console"] = f"This build runs {console} only."
    if not offered["preset"]:
        why["preset"] = "Only with FSR."
    if not offered["scale"]:
        why["scale"] = "Only with the game's own upscaler on Series X."
    if not offered["framegen"]:
        if added:
            why["framegen"] = "Not started from here yet for an added build."
        elif build in FSR_ANY_SIZE:
            why["framegen"] = "Needs FSR 4 in this build (Series X)."
        elif build in XMEM:
            why["framegen"] = "Not in this build" + elsewhere() + "."
        elif build == "coast":
            why["framegen"] = "Needs Series S in this build."
        elif build == "rt":
            why["framegen"] = "Needs FSR in this build."
        else:
            why["framegen"] = "Not in this build."
    if not offered["rt"]:
        why["rt"] = "Not a setting in this build."
    if not offered["mouse"]:
        why["mouse"] = "Only in the coasting build."
    if not offered["fullscreen"]:
        why["fullscreen"] = "Not in this build."
    if not offered["prepare"]:
        why["prepare"] = ("This build always prepares them." if build in XMEM
                          else "Only in the coasting and upstream builds.")
    if not offered["session"]:
        why["session"] = "Only in the coasting and upstream builds."
    if not offered["nosam"]:
        why["nosam"] = "Only in the upstream VIctory-xmem builds."
    for name in ("detail", "dust", "glass", "fps_cap", "pad", "kbm_pc", "skip_intro"):
        if not offered[name]:
            why[name] = "Only in the latest build."
    if not offered["fg_direct"]:
        why["fg_direct"] = ("Only with frame generation on." if build in NEWER else "Only in the latest build.")
    if not offered["rumble"]:
        why["rumble"] = ("Only for a DualSense or DualShock 4." if build in NEWER else "Only in the latest build.")
    for name in ("keep_cmd", "one_call", "rec_ranges", "rec_places"):
        if not offered[name]:
            why[name] = "Only in the latest build."
    if not offered["fsr_shade"]:
        why["fsr_shade"] = "Only with FSR 4." if build in NEWEST else "Only in the latest build."
    if not offered["tile_heap"]:
        why["tile_heap"] = ("Only on Series X; Series S has the smaller heap already." if build in NEWEST
                            else "Only in the latest build.")
    return why


def notes(choice, offered=None):
    """What to know about a choice, by the option it is about (remarks() for
    a window with a line beside each option)."""
    offered = offered or options(choice)
    build = kind(choice["build"])
    said = {}
    if build in XMEM:
        if offered["upscaler"] == "fsr4" and build not in FSR_ANY_SIZE:
            said["upscaler"] = "Goes to 3840x2160 only, shown fitted to the screen."
        if choice[RT_VAR[build]] and choice["build"] not in ADDED:
            cost = rt_cost(build)
            said["rt"] = cost[0].upper() + cost[1:]
    if build in NEWER:
        if choice["detail"] != "own":
            said["detail"] = "Upscaler, FSR quality and ray tracing stay as set above."
        if choice["glass"]:
            said["glass"] = TRANSLATE_AGAIN
    if build in NEWEST:
        if offered["fsr_shade"] and choice["fsr_shade"] != "own" and offered["framegen"] and choice["framegen"]:
            said["fsr_shade"] = "With frame generation on, some runs still come out dark (upstream's measure)."
        if offered["tile_heap"] and choice["tile_heap"] != "own":
            said["tile_heap"] = "Less RAM; the game may load textures late or blurry, or have problems Series S has not."
        if choice["rec_ranges"]:
            said["rec_ranges"] = TRANSLATE_AGAIN
        if choice["rec_places"] != "off":
            said["rec_places"] = TRANSLATE_AGAIN
    if choice["panel"] == "default" and build in COASTING:
        # victory-play-coasting.sh sets VICTORY_PANEL=1 when nothing else is asked.
        said["panel"] = "This build shows it unless you pick Hide."
    return said


def upscaler_list(choice, offered=None):
    """Every upscaler for the window: "on" (can be picked), "off" (this build
    has it, not with these settings) or "absent" (not in this build)."""
    offered = offered or options(choice)
    build = kind(choice["build"])
    other = {**choice, "consoles": {**choice["consoles"],
                                    build: "series-s" if offered["console"] == "series-x" else "series-x"}}
    elsewhere = options(other)["upscalers"] if offered["console_choice"] else []
    listed = []
    for key, label in UPSCALERS:
        if key in offered["upscalers"]:
            state, why = "on", ""
        elif key in elsewhere:
            state = "off"
            why = f"Needs {'Series S' if offered['console'] == 'series-x' else 'Series X'} in this build."
        else:
            state, why = "absent", "Not in this build."
        if key == "fsr4" and build in XMEM:
            label = "AMD FSR 4" if build in FSR_ANY_SIZE else "AMD FSR 4 to 4K"
        listed.append({"key": key, "label": label, "state": state, "why": why})
    return listed


def describe(choice):
    """All the window shows for a choice, in one answer."""
    offered = options(choice)
    build = kind(choice["build"])
    env, script = command(choice)
    tags = {}
    if build in XMEM and offered["upscaler"] == "fsr4":
        tags["upscaler"] = UNTRIED
    if offered["fullscreen"]:
        tags["fullscreen"] = UNTRIED
    for name in ("detail", "glass", "fps_cap", "fg_direct", "pad", "kbm_pc", "fsr_shade", "tile_heap", "keep_cmd",
                 "one_call", "rec_ranges", "rec_places"):
        if offered[name]:
            tags[name] = UNTRIED
    return {
        "offered": offered,
        "why": reasons(choice, offered),
        "upscalers": upscaler_list(choice, offered),
        # Where the window's upscaler and ray tracing controls keep their choice.
        "vars": {"upscaler": upscaler_var(build), "rt": RT_VAR.get(build, "rt")},
        "tags": tags,
        "rendered": rendered(choice, offered),
        "render": render_size(choice, offered)[0],
        "remarks": remarks(choice, offered),
        "notes": notes(choice, offered),
        "expected": expected(choice, offered),
        "bench": BENCH.get(choice["build"], (None, None))[0],
        "command": shown(choice),
        "script": script,
        "env": env,
        "profile": env.get("COASTING_PROFILE"),
        "facts": build_facts(choice["build"]),
    }


def profile(choice, offered, script):
    """The session's name (victory-data/sessions/<date>-<name>): the profile
    script's, and what differs from it. None: the script's own."""
    framegen = offered["framegen"] and choice["framegen"]
    base = {"coast-fg.sh": "coast-fg", "coast-fsr4.sh": "coast-fsr4", "coast-upstream.sh": "coast-upstream",
            "coast-latest.sh": "coast-latest", "coast-main.sh": "coast-main",
            "coast-hwrt.sh": "coast-hwrt", "coast-next.sh": "coast-next"}.get(script)
    parts = []
    if base is None:
        base = "coast-own"
        if framegen:
            parts.append("fg")
    build = kind(choice["build"])
    if choice["build"] in ADDED:
        # Its own name: its sessions are not the starred build's.
        base = choice["build"]
    if build in XMEM:
        if offered["rt"] and choice[RT_VAR[build]]:
            parts.append("rt")
        if offered["upscaler"] == "fsr4":
            parts.append("fsr4")
        if build in FSR_ANY_SIZE and framegen:
            parts.append("fg")
    if offered["console"] != CONSOLE_CHOICE[build]:
        parts.append(offered["console"].replace("-", ""))
    if offered["preset"] and choice["preset"] != "quality":
        parts.append(choice["preset"])
    if offered["output"] != "1920x1080":
        parts.append(offered["output"].split("x")[1] + "p")
    if offered["scale"] and choice["scale"] != "default":
        parts.append("scale" + choice["scale"])
    if offered["prepare"] and not choice["prepare"]:
        parts.append("noprep")
    if offered["nosam"] and not choice["nosam"]:
        parts.append("nonosam")
    if offered["detail"] and choice["detail"] != "own":
        parts.append(choice["detail"])
    if offered["glass"] and choice["glass"]:
        parts.append("glass")
    if offered["fps_cap"] and choice["fps_cap"] != "own":
        parts.append("cap" + choice["fps_cap"])
    if offered["fg_direct"] and framegen and choice["fg_direct"]:
        parts.append("direct")
    if offered["fsr_shade"] and choice["fsr_shade"] != "own":
        parts.append({"brighter": "fsrbright", "level": "fsrlevel"}[choice["fsr_shade"]])
    if offered["tile_heap"] and choice["tile_heap"] != "own":
        parts.append("heap" + choice["tile_heap"])
    for name, part in (("keep_cmd", "keepcmd"), ("one_call", "onecall"), ("rec_ranges", "ranges")):
        if offered[name] and choice[name]:
            parts.append(part)
    if offered["rec_places"] and choice["rec_places"] != "off":
        parts.append("places" + choice["rec_places"])
    if not parts and base != "coast-own" and choice["build"] not in ADDED:
        return None
    return "-".join([base] + parts)


def command(choice):
    """The variables and the launcher script for a choice."""
    offered = options(choice)
    build = kind(choice["build"])
    console, upscaler, preset = offered["console"], offered["upscaler"], choice["preset"]
    framegen = offered["framegen"] and choice["framegen"]
    script = SCRIPTS[build]
    env = {}
    if choice["build"] in ADDED:
        # The starred build's launcher on another tree, with caches of its own
        # (a tree's translated shaders and pipelines are not another's).
        one = ADDED[choice["build"]]
        env["COASTING_TREE"] = one["name"]
        if one["build"] != "fast":
            env["COASTING_BUILD"] = one["build"]
        env["VICTORY_CACHE_PATH"] = os.path.join(HERE, "victory-data", "cache-add-" + one["name"])
        env["MESA_SHADER_CACHE_DIR"] = os.path.join(HERE, "victory-data", "cache-mesa-add-" + one["name"])
    if offered["output"] != "1920x1080":
        env["VICTORY_OUTPUT"] = offered["output"]
    if offered["scale"] and choice["scale"] != "default":
        env["VICTORY_RENDER_SCALE"] = choice["scale"]
    if choice["panel"] != "default":
        env["VICTORY_PANEL"] = PANEL_ENV[choice["panel"]]
    if build == "coast":
        if console != "series-s":
            env["VICTORY_CONSOLE"] = console
        if upscaler == "fsr4":
            script = "coast-fg.sh" if framegen else "coast-fsr4.sh"
            if preset != "quality":
                env["VICTORY_FSR"] = preset
        else:
            script = "victory-play-coasting.sh"
            if console == "series-s":
                env["VICTORY_FSR"] = "0"
                if not framegen:
                    env["VICTORY_FRAMEGEN"] = "0"
        if choice["mouse"]:
            env["VICTORY_NATIVE_INPUT"] = "1"
    elif build == "upstream" or build in XMEM:
        if console != "series-x":
            env["VICTORY_CONSOLE"] = console
        if build in XMEM:
            if offered["rt"] and choice[RT_VAR[build]]:
                env["COAST_RT"] = "1"
            if upscaler == "fsr4":
                # The build takes 3840x2160 itself; VICTORY_OUTPUT says the same.
                # The newest goes to VICTORY_OUTPUT, and to 4K without it.
                env["VICTORY_FSR_4K"] = preset
                if build in FSR_ANY_SIZE:
                    env["VICTORY_OUTPUT"] = offered["output"]
                    if framegen:
                        env["VICTORY_FIDELITYFX_FRAMEGEN"] = "1"
            if offered["fullscreen"] and choice["fullscreen"]:
                env["VICTORY_FULLSCREEN"] = "1"
        if build in NEWER:
            if choice["detail"] != "own":
                env.update(detail_env(build, choice["detail"]))
            if choice["dust"] != "1":
                env["VICTORY_AMBIENT_ALPHA"] = choice["dust"]
            if choice["glass"]:
                env.update(GLASS_ENV)
            if choice["fps_cap"] != "own":
                env["VICTORY_FRAME_INTERVAL_MS"] = FPS_CAP_MS[choice["fps_cap"]]
            if offered["fg_direct"] and framegen and choice["fg_direct"]:
                env["VICTORY_FIDELITYFX_FRAMEGEN_DIRECT"] = "1"
            if choice["pad"] == "dualsense":
                env["VICTORY_DUALSENSE"] = "1"
            elif choice["pad"] == "dualshock":
                env["VICTORY_DUALSHOCK"] = "1"
            if offered["rumble"]:
                if choice["rumble"] == "off":
                    env["VICTORY_DUALSENSE_RUMBLE"] = "0"
                elif choice["rumble"] != "2":
                    env["VICTORY_RUMBLE_GAIN"] = choice["rumble"]
            if choice["kbm_pc"]:
                env["VICTORY_KBM_PC"] = "1"
            if choice["skip_intro"]:
                env["VICTORY_SKIP_INTRO"] = "1"
        if build in NEWEST:
            if offered["fsr_shade"]:
                env.update(FSR_SHADE_ENV[choice["fsr_shade"]])
            if offered["tile_heap"] and choice["tile_heap"] != "own":
                env["VICTORY_TILE_HEAP_MB"] = choice["tile_heap"]
            for name, var in EXPERIMENTS.items():
                if choice[name]:
                    env[var] = "1"
            if choice["rec_places"] != "off":
                env["VICTORY_RECORD_PLACES"] = choice["rec_places"]
    elif build == "rt":
        if not choice["rt"]:
            env["VICTORY_RT"] = "0"
        if console != "series-x":
            env["VICTORY_CONSOLE"] = console
        if upscaler == "own":
            env.update(VICTORY_UPSCALER="", VICTORY_FFX_SCALE="", VICTORY_FIDELITYFX_DIR="")
        else:
            if upscaler == "fsr3":
                # AMD's own library: it offers this card FSR 3.1.6 at most.
                env["VICTORY_FIDELITYFX_DIR"] = "Z:" + os.path.join(HERE, "victory-data", "fidelityfx-2.4.0").replace("/", "\\")
            if preset != "quality":
                env["VICTORY_FFX_SCALE"] = FFX_SCALES[preset]
            if not framegen:
                env["VICTORY_FIDELITYFX_FRAMEGEN"] = "0"
    if build in COASTING:
        if offered["prepare"] and not choice["prepare"]:
            env.update(VICTORY_PREPARE_PIPELINES="0", VICTORY_PREPARE_PASSES="0")
        if offered["nosam"] and not choice["nosam"]:
            env["NOSAM"] = "0"
        if not choice["session"]:
            env["VICTORY_SESSION"] = "0"
        else:
            name = profile(choice, offered, script)
            if name:
                env["COASTING_PROFILE"] = name
    return env, script


def shown(choice):
    env, script = command(choice)
    return " ".join([f"{name}={shlex.quote(value)}" for name, value in env.items()] + ["./" + script])


def game_pids():
    """The running game's processes (also one that only makes shaders or pipelines)."""
    # The whole command line: the newest trees' process is not named victory.exe.
    found = subprocess.run(["pgrep", "-f", r"victory\.exe (run|shaders|warm)"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    return [int(word) for word in found.split() if word.isdigit()]


def game_running():
    return bool(game_pids())


def build_facts(build):
    """The tree of a build, its commit, and when its exe was built."""
    known = FACTS
    if build not in known:
        tree = TREES[build]
        exe = os.path.join(HERE, tree, EXE)
        if build in ADDED and ADDED[build]["build"] != "fast":
            exe = exe.replace(os.sep + "fast" + os.sep, os.sep + ADDED[build]["build"] + os.sep)
        facts = {"tree": tree, "built": None, "commit": None, "subject": None}
        try:
            facts["built"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(exe)))
        except OSError:
            known[build] = facts
            return facts
        commit = subprocess.run(["git", "-C", os.path.join(HERE, tree), "log", "-1", "--format=%h%n%s"],
                                capture_output=True, text=True).stdout.split("\n")
        if len(commit) >= 2 and commit[0]:
            facts["commit"] = commit[0]
            facts["subject"] = commit[1] if len(commit[1]) <= 60 else commit[1][:59] + "…"
        known[build] = facts
    return known[build]


def build_info(build):
    facts = build_facts(build)
    if facts["built"] is None:
        return f"{facts['tree']}: not built"
    commit = f"commit {facts['commit']} ({facts['subject']})" if facts["commit"] else "no git"
    return f"{facts['tree']}, {commit}; exe built {facts['built']}"


def read_sessions():
    """sessions.tsv's rows, oldest first."""
    try:
        with open(TABLE, encoding="utf-8") as file:
            lines = file.read().splitlines()
    except OSError:
        return []
    return [line.split("\t") for line in lines[1:] if line.strip()]


def summary(row):
    r = dict(zip(SESSION_COLS, row))
    text = (f"{r.get('profile', '?')}, {r.get('world_min', '?')} min in the world: avg {r.get('avg')}, "
            f"10% low {r.get('low10')}, median {r.get('median')}, top 10% {r.get('top10')} fps")
    if r.get("screen_avg", "-") != "-":
        text += f"; on screen avg {r['screen_avg']}, 10% low {r['screen_low10']}"
    return text


def clean(saved):
    """A choice from outside (the last one saved, the app's page): the
    defaults, with each of its values that is one of the allowed ones."""
    choice = {**DEFAULTS, "consoles": dict(CONSOLE_CHOICE)}
    if not isinstance(saved, dict):
        return choice
    allowed = {
        "build": [key for key, *_ in BUILDS],
        "output": OUTPUTS,
        "upscaler": [key for key, _ in UPSCALERS],
        "upscaler_xmem": ["own", "fsr4"],
        "preset": [key for key, _ in PRESETS],
        "scale": [key for key, _ in SCALES],
        "panel": [key for key, _ in PANELS],
        "framegen": [True, False],
        "rt": [True, False],
        "rt_latest": [True, False],
        "rt_main": [True, False],
        "rt_hwrt": [True, False],
        "rt_next": [True, False],
        "mouse": [True, False],
        "fullscreen": [True, False],
        "prepare": [True, False],
        "session": [True, False],
        "detail": [key for key, _ in DETAILS],
        "dust": [key for key, _ in DUSTS],
        "glass": [True, False],
        "fps_cap": [key for key, _ in FPS_CAPS],
        "fg_direct": [True, False],
        "pad": [key for key, _ in PADS],
        "rumble": [key for key, _ in RUMBLES],
        "kbm_pc": [True, False],
        "skip_intro": [True, False],
        "nosam": [True, False],
        "fsr_shade": [key for key, _ in FSR_SHADES],
        "tile_heap": [key for key, _ in TILE_HEAPS],
        "keep_cmd": [True, False],
        "one_call": [True, False],
        "rec_ranges": [True, False],
        "rec_places": [key for key, _ in RECORD_PLACES],
    }
    for name, values in allowed.items():
        # "is": 1 is not True here.
        if any(saved.get(name) is value or (isinstance(value, str) and saved.get(name) == value) for value in values):
            choice[name] = saved[name]
    consoles = saved.get("consoles")
    if not isinstance(consoles, dict):
        # The window before: one console, for the ray tracing build.
        consoles = {"rt": saved.get("console")}
    for build in CONSOLE_CHOICE:
        if consoles.get(build) in ("series-x", "series-s"):
            choice["consoles"][build] = consoles[build]
    return choice


def load_last():
    try:
        with open(LAST, encoding="utf-8") as file:
            return clean(json.load(file))
    except (OSError, ValueError):
        return clean(None)


def save_last(choice):
    try:
        with open(LAST, "w", encoding="utf-8") as file:
            json.dump(choice, file)
    except OSError:
        pass


def window(selftest=False):
    import tkinter as tk
    from tkinter import ttk

    last = load_last()
    root = tk.Tk()
    root.title("VIctory launcher")
    root.resizable(False, False)
    pad = {"padx": 12, "pady": 4}
    grey = {"foreground": "#555"}

    var = {name: (tk.BooleanVar if isinstance(value, bool) else tk.StringVar)(value=value)
           for name, value in last.items() if name != "consoles"}
    consoles = dict(last["consoles"])
    # What the console and upscaler buttons show: the build's own when it has
    # no choice; the choices made stay in `consoles` and var["upscaler"].
    console_shown = tk.StringVar()
    upscaler_shown = tk.StringVar()
    # The output size too: FSR 4 in the upstream trees takes 3840x2160 itself.
    output_shown = tk.StringVar()
    preview, info, size, remark = tk.StringVar(), tk.StringVar(), tk.StringVar(), tk.StringVar()
    status = tk.StringVar(value="Ready.")
    child = {"process": None, "before": set()}
    busy = [False]

    def choice():
        picked = {name: v.get() for name, v in var.items()}
        picked["consoles"] = dict(consoles)
        return picked

    # The build
    builds = ttk.LabelFrame(root, text="Build")
    builds.grid(row=0, column=0, columnspan=2, sticky="ew", **pad)
    for row, (key, _, label, note, _) in enumerate(BUILDS):
        ttk.Radiobutton(builds, text=label, value=key, variable=var["build"]).grid(
            row=row, column=0, sticky="w", padx=8, pady=1)
        ttk.Label(builds, text=note, **grey).grid(row=row, column=1, sticky="w", padx=8)
    ttk.Label(builds, textvariable=info, **grey).grid(row=len(BUILDS), column=0, columnspan=2, sticky="w",
                                                      padx=8, pady=(4, 6))

    # The picture
    picture = ttk.LabelFrame(root, text="Picture")
    picture.grid(row=1, column=0, sticky="nsew", **pad)
    groups = {name: [] for name in ("output", "console", "preset", "scale", "framegen", "rt", "mouse",
                                    "fullscreen", "prepare", "session")}
    upscaler_buttons = {}

    def radios(frame, row, label, items, variable, group=None, columns=1):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="nw", padx=8, pady=3)
        box = ttk.Frame(frame)
        box.grid(row=row, column=1, sticky="w", pady=3)
        made = {}
        for i, (key, text) in enumerate(items):
            button = ttk.Radiobutton(box, text=text, value=key, variable=variable)
            button.grid(row=i // columns, column=i % columns, sticky="w", padx=(0, 10))
            made[key] = button
            if group is not None:
                groups[group].append(button)
        return made

    radios(picture, 0, "Output size", OUTPUT_NAMES, output_shown, "output", columns=5)
    radios(picture, 1, "Console detail", CONSOLES, console_shown, "console", columns=2)
    upscaler_buttons.update(radios(picture, 2, "Upscaler", UPSCALERS, upscaler_shown))
    radios(picture, 3, "FSR preset", PRESETS, var["preset"], "preset")
    radios(picture, 4, "Render scale\n(the game's own\nupscaler, Series X)", SCALES, var["scale"], "scale", columns=2)
    ttk.Label(picture, textvariable=size, **grey).grid(row=5, column=0, columnspan=2, sticky="w", padx=8, pady=3)
    framegen_box = ttk.Checkbutton(picture, text="Frame generation: about twice the frames on screen",
                                   variable=var["framegen"])
    framegen_box.grid(row=6, column=0, columnspan=2, sticky="w", padx=8, pady=3)
    groups["framegen"].append(framegen_box)
    # One box, a setting for each build that has one (RT_VAR).
    rt_box = ttk.Checkbutton(picture, text="Ray tracing (much more work for the card)", variable=var["rt"])
    rt_box.grid(row=7, column=0, columnspan=2, sticky="w", padx=8, pady=3)
    groups["rt"].append(rt_box)
    ttk.Label(picture, textvariable=remark, wraplength=470, **grey).grid(
        row=8, column=0, columnspan=2, sticky="w", padx=8, pady=(3, 6))

    # Play options
    play_options = ttk.LabelFrame(root, text="Play")
    play_options.grid(row=1, column=1, sticky="nsew", **pad)
    radios(play_options, 0, "Stats panel (fps, frame times; F3 in the game)", PANELS, var["panel"], columns=2)
    checks = [
        ("mouse", "Keyboard + mouse look (coasting: grabs the mouse;\nF2, F6 or ` frees it)"),
        ("fullscreen", "Borderless full screen (the starred build): the\npicture fitted to the screen"),
        ("prepare", "Prepare pipelines at start (coasting, upstream:\nfewer stutters, a slower start)"),
        ("session", "Keep the session's frame rate (coasting and\nupstream builds): shown when the game closes"),
    ]
    for row, (name, text) in enumerate(checks, start=1):
        box = ttk.Checkbutton(play_options, text=text, variable=var[name])
        box.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=3)
        groups[name].append(box)

    # The command
    command_frame = ttk.LabelFrame(root, text="Command (from this folder)")
    command_frame.grid(row=2, column=0, columnspan=2, sticky="ew", **pad)
    command_frame.columnconfigure(0, weight=1)
    entry = ttk.Entry(command_frame, textvariable=preview, state="readonly", width=110)
    entry.grid(row=0, column=0, sticky="ew", padx=8, pady=6)

    def copy():
        root.clipboard_clear()
        root.clipboard_append(preview.get())

    ttk.Button(command_frame, text="Copy", command=copy).grid(row=0, column=1, padx=(0, 8))

    bottom = ttk.Frame(root)
    bottom.grid(row=3, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 12))
    bottom.columnconfigure(0, weight=1)
    ttk.Label(bottom, textvariable=status, wraplength=820).grid(row=0, column=0, sticky="w")
    sessions_button = ttk.Button(bottom, text="Sessions...")
    sessions_button.grid(row=0, column=1, sticky="e", padx=(0, 8))
    play = ttk.Button(bottom, text="Play")
    play.grid(row=0, column=2, sticky="e")

    def refresh(*_):
        if busy[0]:
            return
        busy[0] = True
        try:
            picked = choice()
            offered = options(picked)
            console_shown.set(offered["console"])
            upscaler_shown.set(offered["upscaler"])
            output_shown.set(offered["output"])
            rt_box.configure(variable=var[RT_VAR.get(kind(picked["build"]), "rt")])
            for name, widgets in groups.items():
                on = offered[name + "_choice"] if name + "_choice" in offered else offered[name]
                for widget in widgets:
                    widget.state(["!disabled"] if on else ["disabled"])
            for key, button in upscaler_buttons.items():
                button.state(["!disabled"] if key in offered["upscalers"] else ["disabled"])
            size.set(rendered(picked, offered))
            remark.set(remarks(picked, offered))
            info.set("Selected: " + build_info(picked["build"]))
            preview.set(shown(picked))
        finally:
            busy[0] = False

    def console_picked(*_):
        if not busy[0] and kind(var["build"].get()) in CONSOLE_CHOICE:
            consoles[kind(var["build"].get())] = console_shown.get()
        refresh()

    def upscaler_picked(*_):
        if not busy[0]:
            var[upscaler_var(kind(var["build"].get()))].set(upscaler_shown.get())
        refresh()

    def output_picked(*_):
        if not busy[0]:
            var["output"].set(output_shown.get())
        refresh()

    def watch():
        process = child["process"]
        if process is None:
            return
        code = process.poll()
        if code is None:
            root.after(1000, watch)
            return
        child["process"] = None
        play.state(["!disabled"])
        new = [row for row in read_sessions() if row and row[0] not in child["before"]]
        if new:
            status.set("Last session: " + summary(new[-1]))
        else:
            status.set("The game closed." if code == 0 else f"The launcher ended with code {code}; see the terminal.")

    def start():
        if child["process"] is not None or game_running():
            status.set("The game is already running.")
            return
        picked = choice()
        env, script = command(picked)
        save_last(picked)
        child["before"] = {row[0] for row in read_sessions() if row}
        try:
            child["process"] = subprocess.Popen([os.path.join(HERE, script)], cwd=HERE, env={**os.environ, **env})
        except OSError as error:
            status.set(f"Could not start {script}: {error}")
            return
        play.state(["disabled"])
        status.set(f"Running: {shown(picked)}")
        root.after(1000, watch)

    def sessions_window():
        top = tk.Toplevel(root)
        top.title("Play sessions")
        ttk.Label(top, wraplength=1100, **grey, text=(
            "Rendered frames in the world only (menus, the map and loading screens left out). "
            "10% / 1% low: the slowest 10% / 1% of frames, averaged; top 10%: the fastest 10%. "
            ">50ms/min: hitches a minute. Screen: with frame generation, what is shown, per second. "
            "Newest first; the frame logs are in victory-data/sessions.")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=8, pady=6)
        table = ttk.Treeview(top, columns=list(range(len(SESSION_HEAD))), show="headings", height=16)
        for i, name in enumerate(SESSION_HEAD):
            table.heading(i, text=name)
            table.column(i, width=(175 if i == 0 else 200 if i == 1 else 74), anchor=("w" if i < 2 else "e"),
                         stretch=False)
        table.grid(row=1, column=0, sticky="nsew", padx=(8, 0))
        scroll = ttk.Scrollbar(top, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.grid(row=1, column=1, sticky="ns", padx=(0, 8))
        buttons = ttk.Frame(top)
        buttons.grid(row=2, column=0, columnspan=2, sticky="e", padx=8, pady=8)

        def fill():
            table.delete(*table.get_children())
            for row in reversed(read_sessions()):
                table.insert("", "end", values=row[:len(SESSION_HEAD)])

        def folder():
            os.makedirs(SESSIONS, exist_ok=True)
            subprocess.Popen(["xdg-open", SESSIONS], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ttk.Button(buttons, text="Open folder", command=folder).grid(row=0, column=0, padx=4)
        ttk.Button(buttons, text="Refresh", command=fill).grid(row=0, column=1, padx=4)
        ttk.Button(buttons, text="Close", command=top.destroy).grid(row=0, column=2, padx=4)
        fill()
        return top

    play.configure(command=start)
    sessions_button.configure(command=sessions_window)
    for name, v in var.items():
        v.trace_add("write", refresh)
    console_shown.trace_add("write", console_picked)
    upscaler_shown.trace_add("write", upscaler_picked)
    output_shown.trace_add("write", output_picked)
    refresh()

    if selftest:
        for key, *_ in BUILDS:
            var["build"].set(key)
        sessions_window()
        root.update()
        root.destroy()
        return
    root.mainloop()


def every_choice(builds=None):
    for values in itertools.product(
            builds or [key for key, *_ in BUILTIN if here(key)], OUTPUTS, ["series-x", "series-s"],
            [key for key, _ in UPSCALERS],
            [key for key, _ in PRESETS], [key for key, _ in SCALES], [key for key, _ in PANELS],
            *[[True, False]] * 6):
        build, output, console, upscaler, preset, scale, panel, framegen, rt, rt_latest, mouse, prepare, session = values
        # The upstream trees' own settings ride on ones those builds do not
        # read (the upscaler of three, frame generation, keyboard and mouse).
        yield {**DEFAULTS, "build": build, "output": output, "upscaler": upscaler,
               "upscaler_xmem": "fsr4" if upscaler == "fsr4" else "own", "preset": preset, "scale": scale,
               "panel": panel, "framegen": framegen, "rt": rt, "rt_latest": rt_latest, "rt_main": framegen,
               "rt_hwrt": framegen, "rt_next": rt_latest,
               "mouse": mouse, "fullscreen": mouse, "prepare": prepare,
               "session": session, "consoles": {key: console for key in CONSOLE_CHOICE}}


def check_added():
    """An added build's commands, on a made-up tree. Nothing of the user's is
    read or written: the lists are put back as they were."""
    import tempfile
    problems = []
    before = (dict(ADDED), set(HIDDEN))
    with tempfile.TemporaryDirectory() as folder:
        tree = os.path.join(folder, "Some Fork")
        os.makedirs(os.path.join(tree, "apps", "victory", "src"))
        open(os.path.join(tree, "Cargo.toml"), "w").close()
        with open(os.path.join(tree, "apps", "victory", "src", "main.rs"), "w") as file:
            file.write('env("VICTORY_FSR_4K"); env("VICTORY_BVH_BUILDER");')
        try:
            for wrong in (folder, os.path.join(HERE, TREES[STARRED])):
                try:
                    add_build(wrong, save=False)
                    problems.append(f"added what is no new tree: {wrong}")
                except ValueError:
                    pass
            ADDED.clear()
            HIDDEN.clear()
            key = add_build(tree, save=False)
            name = ADDED[key]["name"]
            if key != "add-some-fork" or ADDED[key]["has"] != ["fsr4", "rt"] or key not in [row[0] for row in BUILDS]:
                problems.append(f"added build: {key} {ADDED[key]}")
            if os.path.lexists(os.path.join(HERE, "coasting", name)):
                problems.append("a link was made without save")
            count = 0
            for picked in every_choice([key]):
                count += 1
                picked = clean(picked)
                offered, (env, script) = options(picked), command(picked)
                wanted = {"COASTING_TREE": name, "VICTORY_CACHE_PATH": os.path.join(HERE, "victory-data", "cache-add-" + name),
                          "MESA_SHADER_CACHE_DIR": os.path.join(HERE, "victory-data", "cache-mesa-add-" + name)}
                if (script != SCRIPTS[STARRED] or any(env.get(k) != v for k, v in wanted.items())
                        or any(k in env for k in ("VICTORY_FULLSCREEN", "VICTORY_RENDER_SCALE", "VICTORY_FSR",
                                                  "VICTORY_FRAMEGEN", "VICTORY_NATIVE_INPUT"))
                        or picked["rt_main"] != ("COAST_RT" in env)
                        or offered["fullscreen"] or offered["scale"] or offered["framegen"]
                        or (picked["session"] and not env.get("COASTING_PROFILE", "").startswith(key))
                        or not describe(picked)["command"]):
                    problems.append(f"added build: {shown(picked)}")
            remove_build(key, save=False)
            if ADDED or key in SCRIPTS or clean({"build": key})["build"] != STARRED:
                problems.append("an added build stayed after its removal")
            hidden = next((row[0] for row in BUILDS if row[0] != STARRED), None)
            if hidden:
                remove_build(hidden, save=False)
                if hidden in [row[0] for row in BUILDS]:
                    problems.append("a hidden build is still listed")
                restore_builds(save=False)
                if hidden not in [row[0] for row in BUILDS]:
                    problems.append("a hidden build did not come back")
            try:
                remove_build(STARRED, save=False)
                problems.append("the starred build was removed")
            except ValueError:
                pass
            print(f"an added build: {count} combinations")
        finally:
            ADDED.clear()
            ADDED.update(before[0])
            HIDDEN.clear()
            HIDDEN.update(before[1])
            list_builds()
    return problems


def check():
    """Every combination's command: a script that is there, and only the
    variables its build reads."""
    problems, seen = [], set()
    count = 0
    for picked in every_choice():
        count += 1
        offered = options(picked)
        env, script = command(picked)
        build = picked["build"]

        def bad(why):
            problems.append(f"{why}: {shown(picked)}")

        if not os.access(os.path.join(HERE, script), os.X_OK):
            bad(f"no launcher {script}")
        if env.get("VICTORY_OUTPUT", "1920x1080") not in OUTPUTS:
            bad("output")
        if build == "coast":
            if offered["console"] == "series-x" and ("VICTORY_FSR" in env or script in ("coast-fg.sh", "coast-fsr4.sh")):
                bad("FSR 4 or frame generation on Series X")
        if build not in ("coast",) and "VICTORY_NATIVE_INPUT" in env:
            bad("keyboard and mouse outside coasting")
        if build not in COASTING and any(k in env for k in ("COASTING_PROFILE", "VICTORY_SESSION")):
            bad("coasting options outside coasting")
        if build not in PREPARE and "VICTORY_PREPARE_PIPELINES" in env:
            bad("prepared pipelines where it is not a setting")
        if build not in XMEM and any(k in env for k in ("COAST_RT", "VICTORY_FSR_4K")):
            bad("the upstream trees' ray tracing or FSR 4 in another build")
        if build in XMEM and any(k in ("VICTORY_FSR", "VICTORY_FRAMEGEN") for k in env):
            bad("the other builds' FSR or frame generation in an upstream tree")
        if "VICTORY_FSR_4K" in env:
            if env["VICTORY_FSR_4K"] not in PRESET_SCALE:
                bad("FSR 4 preset")
            if ("VICTORY_CONSOLE" in env or "VICTORY_RENDER_SCALE" in env
                    or env.get("VICTORY_OUTPUT") != ("3840x2160" if build not in FSR_ANY_SIZE else offered["output"])):
                bad("FSR 4 to 4K off Series X, at another output or with a render scale")
        if "VICTORY_FIDELITYFX_FRAMEGEN" in env and (build not in FSR_ANY_SIZE or "VICTORY_FSR_4K" not in env):
            bad("upstream's frame generation without its FSR 4")
        if build not in FULLSCREEN and "VICTORY_FULLSCREEN" in env:
            bad("full screen in a build without it")
        if build in XMEM and (script != SCRIPTS[build] or (picked[RT_VAR[build]]) != ("COAST_RT" in env)):
            bad("the upstream tree's launcher or ray tracing")
        if "VICTORY_RENDER_SCALE" in env and not offered["scale"]:
            bad("render scale without the game's own Series X upscaler")
        name = env.get("COASTING_PROFILE")
        if name is not None and not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            bad("profile name")
        seen.add(shown(picked))
    problems += check_added()
    newer, count_newer = check_newer()
    problems += newer
    count += count_newer
    for problem in problems[:20]:
        print(problem)
    print(f"{count} combinations, {len(seen)} different commands, {len(problems)} problems")
    return not problems


def check_newer():
    """Every combination of the latest build's own settings, with and
    without FSR 4 and frame generation: only the variables they stand for."""
    problems, count = [], 0
    ours = {"VICTORY_AMBIENT_ALPHA", "VICTORY_FRAME_INTERVAL_MS", "VICTORY_FIDELITYFX_FRAMEGEN_DIRECT",
            "VICTORY_DUALSENSE", "VICTORY_DUALSHOCK", "VICTORY_DUALSENSE_RUMBLE", "VICTORY_RUMBLE_GAIN",
            "VICTORY_KBM_PC", "VICTORY_SKIP_INTRO"} | set(GLASS_ENV)
    for build in [b for b in NEWER if here(b)]:
        for key, _ in DETAILS[1:]:
            if not detail_env(build, key):
                problems.append(f"no detail preset {key} in {TREES[build]}/presets")
        ours_detail = set().union(*(detail_env(build, key) for key, _ in DETAILS[1:]))
        for values in itertools.product(["own", "fsr4"], [True, False], [k for k, _ in DETAILS], [k for k, _ in DUSTS],
                                        [True, False], [k for k, _ in FPS_CAPS], [True, False], [k for k, _ in PADS],
                                        [k for k, _ in RUMBLES], [True, False], [True, False]):
            up, fg, detail, dust, glass, cap, direct, pad, rumble, kbm, intro = values
            picked = {**DEFAULTS, "consoles": dict(CONSOLE_CHOICE), "build": build, "upscaler_xmem": up,
                      "framegen": fg, "detail": detail, "dust": dust, "glass": glass, "fps_cap": cap,
                      "fg_direct": direct, "pad": pad, "rumble": rumble, "kbm_pc": kbm, "skip_intro": intro}
            count += 1
            env, _ = command(picked)

            def bad(why):
                problems.append(f"{why}: {shown(picked)}")

            if any(k in env for k in PRESET_SKIP if k != "VICTORY_FSR_4K") or (
                    "VICTORY_FSR_4K" in env and up != "fsr4"):
                bad("a preset set the upscaler or ray tracing")
            if ("VICTORY_FIDELITYFX_FRAMEGEN_DIRECT" in env) != (up == "fsr4" and fg and direct):
                bad("direct frame generation")
            if pad == "xbox" and any(k in env for k in ("VICTORY_DUALSENSE_RUMBLE", "VICTORY_RUMBLE_GAIN")):
                bad("Sony rumble without a Sony pad")
            if glass != all(env.get(k) == v for k, v in GLASS_ENV.items()):
                bad("glass")
            if detail != "own" and any(env.get(k) != v for k, v in detail_env(build, detail).items()):
                bad("detail preset")
            unknown = [k for k in env if k.startswith("VICTORY_") and k not in ours | ours_detail
                       and k not in ("VICTORY_FSR_4K", "VICTORY_OUTPUT", "VICTORY_FIDELITYFX_FRAMEGEN")]
            if unknown:
                bad("unexpected " + ",".join(unknown))
    for build in [key for key, *_ in BUILTIN if here(key) and key not in NEWER]:
        env, _ = command({**DEFAULTS, "consoles": dict(CONSOLE_CHOICE), "build": build, "detail": "ultra",
                          "glass": True, "pad": "dualsense", "rumble": "off", "kbm_pc": True, "skip_intro": True,
                          "fps_cap": "60", "dust": "0"})
        if any(k in env for k in {"VICTORY_DUALSENSE", "VICTORY_KBM_PC", "VICTORY_SKIP_INTRO",
                                  "VICTORY_FRAME_INTERVAL_MS", "VICTORY_AMBIENT_ALPHA", "VICTORY_LOD_SCALE"}
               | set(GLASS_ENV)):
            problems.append(f"the latest build's settings in {build}")
    for build in [key for key, *_ in BUILTIN if here(key)]:
        for on in (True, False):
            env, _ = command({**DEFAULTS, "consoles": dict(CONSOLE_CHOICE), "build": build, "nosam": on})
            count += 1
            if ("NOSAM" in env) != (build in XMEM and not on):
                problems.append(f"NOSAM in {build} with nosam {on}")
    newest, count_newest = check_newest()
    return problems + newest, count + count_newest


def check_newest():
    """Every combination of the settings of 8bf4878, with and without FSR 4,
    on either console: only the variables they stand for, and only where
    they apply."""
    problems, count = [], 0
    ours = {"VICTORY_FSR_AUTO_EXPOSURE", "VICTORY_FSR_PRE_EXPOSURE", "VICTORY_TILE_HEAP_MB",
            "VICTORY_RECORD_PLACES"} | set(EXPERIMENTS.values())
    for build in [b for b in NEWEST if here(b)]:
        for values in itertools.product(["series-x", "series-s"], ["own", "fsr4"], [True, False],
                                        [k for k, _ in FSR_SHADES], [k for k, _ in TILE_HEAPS], [True, False],
                                        [True, False], [True, False], [k for k, _ in RECORD_PLACES]):
            console, up, fg, shade, heap, keep, one, ranges, places = values
            picked = {**DEFAULTS, "consoles": {**CONSOLE_CHOICE, build: console}, "build": build,
                      "upscaler_xmem": up, "framegen": fg, "fsr_shade": shade, "tile_heap": heap,
                      "keep_cmd": keep, "one_call": one, "rec_ranges": ranges, "rec_places": places}
            count += 1
            env, _ = command(picked)
            offered = options(picked)

            def bad(why):
                problems.append(f"{why}: {shown(picked)}")

            fsr4 = offered["upscaler"] == "fsr4"
            if {k: env[k] for k in env if k.startswith("VICTORY_FSR_") and k != "VICTORY_FSR_4K"} != (
                    FSR_SHADE_ENV[shade] if fsr4 else {}):
                bad("FSR 4's shade")
            if env.get("VICTORY_TILE_HEAP_MB") != (heap if console == "series-x" and heap != "own" else None):
                bad("streaming heap")
            for name, var in EXPERIMENTS.items():
                if (env.get(var) == "1") != picked[name]:
                    bad(var)
            if env.get("VICTORY_RECORD_PLACES") != (None if places == "off" else places):
                bad("VICTORY_RECORD_PLACES")
            name = env.get("COASTING_PROFILE") or ""
            if (("keepcmd" in name) != keep or ("onecall" in name) != one or ("ranges" in name) != ranges
                    or ("places" in name) != (places != "off")):
                bad("profile name")
    for build in [key for key, *_ in BUILTIN if here(key) and key not in NEWEST]:
        env, _ = command({**DEFAULTS, "consoles": dict(CONSOLE_CHOICE), "build": build, "upscaler_xmem": "fsr4",
                          "fsr_shade": "level", "tile_heap": "3977", "keep_cmd": True, "one_call": True,
                          "rec_ranges": True, "rec_places": "2"})
        count += 1
        if any(k in env for k in ours):
            problems.append(f"the settings of 8bf4878 in {build}")
    return problems, count


def list_all():
    for key, _, label, _, _ in BUILDS:
        base = {**DEFAULTS, "build": key, "consoles": dict(CONSOLE_CHOICE)}
        variants = [("", {})]
        if key in ("coast", "rt"):
            variants += [(", no frame generation", {"framegen": False}),
                         (", balanced", {"preset": "balanced"}),
                         (", the game's own upscaler", {"upscaler": "own"})]
        if key == "coast":
            variants += [(", Series X", {"consoles": {**CONSOLE_CHOICE, "coast": "series-x"}})]
        if key == "upstream":
            variants += [(", native 1080p", {"scale": "1.0"})]
        if key in XMEM:
            to = "" if key in FSR_ANY_SIZE else " to 4K"
            variants += [(", ray tracing", {RT_VAR[key]: True}),
                         (", Series S", {"consoles": {**CONSOLE_CHOICE, key: "series-s"}}),
                         (", native 1080p", {"scale": "1.0"}),
                         (f", FSR 4 quality{to}", {"upscaler_xmem": "fsr4", "framegen": False}),
                         (f", FSR 4 performance{to}", {"upscaler_xmem": "fsr4", "preset": "performance",
                                                       "framegen": False})]
        if key in FSR_ANY_SIZE:
            variants += [(", FSR 4 quality + frame generation, 1440p",
                          {"upscaler_xmem": "fsr4", "framegen": True, "output": "2560x1440"})]
        if key in FULLSCREEN:
            variants += [(", 1440p full screen", {"output": "2560x1440", "fullscreen": True}),
                         (", 720p", {"output": "1280x720"}), (", 4K", {"output": "3840x2160"})]
        if key == "rt":
            variants += [(", no ray tracing", {"rt": False})]
        variants += [(", 2560x1440", {"output": "2560x1440"})]
        for what, change in variants:
            picked = {**base, **change}
            print(f"{label}{what} ({rendered(picked)}):\n    {shown(picked)}")


if __name__ == "__main__":
    if "--list" in sys.argv[1:]:
        list_all()
    elif "--check" in sys.argv[1:]:
        sys.exit(0 if check() else 1)
    else:
        window(selftest="--selftest" in sys.argv[1:])
