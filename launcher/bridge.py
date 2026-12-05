"""What the app's page can ask for, with no window code in it.

The choices, what each build offers and the command come from victory-gui.py
(describe(), command(), clean()): nothing here makes a command of its own.
The page reaches call() through the window (app.py) or, for a look in a
browser, over 127.0.0.1 (serve()).
"""

import fcntl
import importlib.util
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LAUNCHER = os.path.dirname(os.path.realpath(__file__))
HERE = os.path.dirname(LAUNCHER)
INDEX = os.path.join(LAUNCHER, "ui", "dist", "index.html")
LOG = os.path.join(HERE, "victory-data", "gui-launch.log")
# A picture of the user's own for the left side of the window, if there is one;
# then the brand's (see brand()); with neither, the page draws its own.
BRAND_DIR = os.environ.get("LAUNCHER_BRAND", os.path.join(LAUNCHER, "brand"))
BACKGROUNDS = ([os.path.join(HERE, "victory-data", "launcher", "background." + kind)
                for kind in ("jpg", "jpeg", "png", "webp")]
               + [os.path.join(BRAND_DIR, "keyart." + kind) for kind in ("webp", "jpg", "png")])
MARKS = [os.path.join(BRAND_DIR, "mark." + kind) for kind in ("webp", "png")]
CATALOG = os.path.join(LAUNCHER, "catalog.json")
# The app's name as published. A folder "brand" beside this file gives a copy
# of the app a name and pictures of its own (brand.json, keyart.*, mark.*,
# icon.png); that folder is not part of what is published. LAUNCHER_BRAND
# names another folder for it (one that is not there: the published look).
BRAND = {"name": "VXALL", "long": "VIctory xmem AMD Linux Launcher", "id": "local.vxall.Launcher",
         "command": "vxall", "profile": "vxall-launcher"}
KINDS = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# The names the builds go by in the window (the profile scripts', where there is one).
SHORT = {"main": "coast-main", "hwrt": "coast-hwrt", "coast": "coast-fg", "upstream": "coast-upstream",
         "latest": "coast-latest", "fsr": "exp-fsr", "rt": "fivenine-rt", "exp": "experimental", "ox": "victory-ox",
         "new": "proton-new", "old": "old-fast"}
FAKES = ("ready", "running", "starting", "external", "session", "closing", "stuck", "gone")
METHODS = ("init", "describe", "play", "status", "sessions", "open_sessions", "open_log", "copy", "stats", "close_game",
           "builds")
# What an added build's source can have, in words.
HAS = {"fsr4": "FSR 4 to 4K", "fullscreen": "borderless full screen", "scale": "render scale", "rt": "ray tracing"}
def kept(name, old):
    """A file of the app's in victory-data. A copy of the app from before it
    had this name keeps the file it has."""
    before = os.path.join(HERE, "victory-data", old)
    return before if os.path.exists(before) else os.path.join(HERE, "victory-data", name)


# The stats window (stats.py): the app's own settings, and the lock an open one holds.
STATS = os.path.join(LAUNCHER, "stats.py")
SETTINGS = kept("launcher.json", "gta-linux.json")
STATS_LOCK = kept("launcher-stats.lock", "gta-linux-stats.lock")
# Asks the game's window to close (a program of its own: an X error ends it, not this).
CLOSER = os.path.join(LAUNCHER, "closer.py")
# A game asked to close that is still there after this many seconds did not answer.
STUCK_AFTER = 12
# A forced stop is a request to end first (SIGTERM); asked again this much later, the end (SIGKILL).
FORCE_AGAIN = 3


def logic():
    """victory-gui.py as a module (its name has a dash: no import statement)."""
    spec = importlib.util.spec_from_file_location("victory_gui", os.path.join(HERE, "victory-gui.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def background():
    for path in BACKGROUNDS:
        if os.path.isfile(path):
            return path
    return None


def mark():
    for path in MARKS:
        if os.path.isfile(path):
            return path
    return None


def brand():
    """The app's names: the published ones, or those of the folder "brand"."""
    names = dict(BRAND)
    try:
        with open(os.path.join(BRAND_DIR, "brand.json"), encoding="utf-8") as file:
            saved = json.load(file)
    except (OSError, ValueError):
        return names
    if isinstance(saved, dict):
        for key in ("name", "long"):
            if isinstance(saved.get(key), str) and 0 < len(saved[key]) <= 60 and saved[key].isprintable():
                names[key] = saved[key]
        # These go into file names and commands: plain words only.
        for key in ("id", "command", "profile"):
            if isinstance(saved.get(key), str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,60}", saved[key]):
                names[key] = saved[key]
    return names


def catalog():
    """The trees worth adding as builds (catalog.json), with the steps for each."""
    try:
        with open(CATALOG, encoding="utf-8") as file:
            listed = json.load(file).get("builds") or []
    except (OSError, ValueError, AttributeError):
        return []
    rows = []
    for one in listed:
        if not (isinstance(one, dict) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,39}", str(one.get("name") or ""))
                and re.fullmatch(r"https://[A-Za-z0-9./_-]+", str(one.get("url") or ""))
                and re.fullmatch(r"[A-Za-z0-9._/-]*", str(one.get("branch") or ""))):
            continue
        folder = os.path.join("coasting", one["name"])
        branch = f"--branch {one['branch']} " if one.get("branch") else ""
        rows.append({"name": one["name"], "title": str(one.get("title") or one["name"]), "by": str(one.get("by") or ""),
                     "url": one["url"], "note": str(one.get("note") or ""), "tried": str(one.get("tried") or ""),
                     "fits": one.get("fits") is True, "folder": os.path.join(HERE, folder),
                     "steps": f"cd {shlex.quote(HERE)}\ngit clone {branch}{one['url']} {folder}\n"
                              f"./coasting-build.sh {one['name']}"})
    return rows


def pairs(items):
    return [{"key": key, "label": label} for key, label in items]


class Bridge:
    def __init__(self, dry_run=False, persist=True, fake=None, background_url=None):
        self.gui = logic()
        self.dry_run = dry_run
        # Off for tests: the choice last made stays the user's.
        self.persist = persist
        # A state to show without a game ("running", "starting", "external", "session").
        self.fake = fake
        # In a browser (serve()), the page may ask for one of those states itself.
        self.testing = False
        self.background_url = background_url
        self.child = None
        self.started = 0.0
        self.command = ""
        self.before = set()
        self.session_dir = None
        self.in_game = False
        self.last = None
        self.external_seen = (0.0, False)
        # The stats window this app opened, and whether it goes with the game.
        self.stats_child = None
        self.stats_with_game = False
        self.stats_pretend = False
        self.kept = {}
        # When the game was asked to close, and when it was last forced to.
        self.close_asked = 0.0
        self.forced = 0.0
        # Set by the window.
        self.copy_text = None
        # Set by the window: its folder dialog, and where the brand's mark is for a browser.
        self.pick_folder = None
        self.mark_url = None
        self.on_start = None
        self.on_end = None

    # The page's calls

    def call(self, method, args=None):
        if method not in METHODS:
            raise ValueError(f"no such call: {method}")
        return getattr(self, method)(args)

    def init(self, _=None):
        gui = self.gui
        choice = gui.load_last()
        path = background()
        names = brand()
        sign = mark()
        return {
            "brand": {"name": names["name"], "long": names["long"],
                      "mark": (self.mark_url or "file://" + sign) if sign else None},
            "builds": self.build_rows(),
            "hidden": self.hidden_rows(),
            "catalog": catalog(),
            "picker": self.pick_folder is not None,
            "outputs": pairs(gui.OUTPUT_NAMES),
            "presets": pairs(gui.PRESETS),
            "scales": pairs(gui.SCALES),
            "panels": pairs(gui.PANELS),
            "consoles": pairs(gui.CONSOLES),
            "details": pairs(gui.DETAILS),
            "dusts": pairs(gui.DUSTS),
            "fps_caps": pairs(gui.FPS_CAPS),
            "pads": pairs(gui.PADS),
            "rumbles": pairs(gui.RUMBLES),
            "fsr_shades": pairs(gui.FSR_SHADES),
            "tile_heaps": pairs(gui.TILE_HEAPS),
            "record_places": pairs(gui.RECORD_PLACES),
            "choice": choice,
            "described": gui.describe(choice),
            "status": self.status(),
            "sessions": self.sessions(),
            "stats": self.stats(),
            "background": (self.background_url or "file://" + path) if path else None,
            "folder": HERE,
        }

    def build_rows(self):
        gui = self.gui
        rows = []
        for key, _, label, note, tree in gui.BUILDS:
            added = gui.ADDED.get(key)
            rows.append({"key": key, "short": added["name"] if added else SHORT.get(key, key),
                         "label": label.replace("★ ", ""), "note": note, "tree": tree,
                         "starred": key == gui.STARRED, "facts": gui.build_facts(key),
                         "bench": gui.BENCH.get(key, (None, None))[0], "added": bool(added),
                         "removable": key != gui.STARRED,
                         "has": [HAS[one] for one in added["has"]] if added else None})
        return rows

    def hidden_rows(self):
        gui = self.gui
        return [{"key": key, "short": SHORT.get(key, key), "label": label.replace("★ ", "")}
                for key, _, label, *_ in gui.BUILTIN if key in gui.HIDDEN and gui.here(key)]

    def builds(self, asked=None):
        """The list of builds, after one change to it: {"op": "add", "folder"},
        {"op": "remove", "key"}, {"op": "restore"} (the hidden ones back) or
        {"op": "pick"} (the window's folder dialog; its answer comes as an
        event). "choice" is the page's choice, answered as it stands after."""
        gui = self.gui
        asked = asked if isinstance(asked, dict) else {}
        op = asked.get("op")
        # A look at the page, a test: the list changes for this run only.
        save = self.persist and not self.testing and not self.fake
        choice = gui.clean(asked.get("choice")) if asked.get("choice") is not None else gui.load_last()
        ok, message = True, ""
        try:
            if op == "add":
                title = asked.get("title") if isinstance(asked.get("title"), str) else None
                if not isinstance(asked.get("folder"), str) or not asked["folder"].strip():
                    raise ValueError("Which folder? The one with the tree's Cargo.toml.")
                key = gui.add_build(asked["folder"], title, save=save)
                choice["build"] = key
                added = gui.ADDED.get(key)
                if added is None:
                    message = "That build was hidden: it is back in the list."
                else:
                    found = ", ".join(HAS[one] for one in added["has"]) or "none of the optional switches"
                    message = f"Added {added['title']}. In its source: {found}."
                    if gui.build_facts(key)["built"] is None:
                        message += f" Not built yet: ./coasting-build.sh {added['name']}"
            elif op == "remove":
                key = asked.get("key")
                if key == choice["build"] and (self.running() or gui.game_running()):
                    raise ValueError("That build is running: close the game first.")
                gui.remove_build(key if isinstance(key, str) else "", save=save)
                message = "Hidden. Nothing was deleted." if key in gui.HIDDEN else "Taken off the list. Its folder is untouched."
            elif op == "restore":
                gui.restore_builds(save=save)
            elif op == "pick":
                if self.pick_folder is None:
                    raise ValueError("No folder dialog here: type the folder.")
                self.pick_folder()
            elif op is None:
                # A tree built since the last look says so.
                gui.FACTS.clear()
            else:
                raise ValueError(f"no such change: {op}")
        except ValueError as error:
            ok, message = False, str(error)
        except OSError as error:
            ok, message = False, f"Could not write it: {error.strerror or error}"
        choice = gui.clean(choice)
        if save and op in ("add", "remove"):
            gui.save_last(choice)
        return {"ok": ok, "message": message, "builds": self.build_rows(), "hidden": self.hidden_rows(),
                "choice": choice, "described": gui.describe(choice)}

    def describe(self, choice):
        choice = self.gui.clean(choice)
        if self.persist:
            self.gui.save_last(choice)
        return {"choice": choice, "described": self.gui.describe(choice)}

    def play(self, choice):
        gui = self.gui
        choice = gui.clean(choice)
        if self.running() or gui.game_running():
            return {"started": False, "message": "The game is already running."}
        if choice["build"] in gui.ADDED:
            gui.FACTS.pop(choice["build"], None)
            if gui.build_facts(choice["build"])["built"] is None:
                return {"started": False, "message": "This build has no victory.exe yet. In a terminal: "
                                                     f"./coasting-build.sh {gui.ADDED[choice['build']]['name']}"}
        env, script = gui.command(choice)
        if self.dry_run:
            print(json.dumps({"script": script, "env": env}), flush=True)
            return {"started": False, "message": "Dry run, nothing started: " + gui.shown(choice)}
        if self.persist:
            gui.save_last(choice)
        self.before = {row[0] for row in gui.read_sessions() if row}
        try:
            # No terminal behind the app: what the launcher prints goes to a file.
            with open(LOG, "wb") as log:
                self.child = subprocess.Popen([os.path.join(HERE, script)], cwd=HERE, env={**os.environ, **env},
                                              stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                              start_new_session=True)
        except OSError as error:
            self.child = None
            return {"started": False, "message": f"Could not start {script}: {error}"}
        self.started = time.time()
        self.command = gui.shown(choice)
        self.session_dir, self.in_game, self.last = None, False, None
        if self.settings().get("stats_auto") and not self.stats_open():
            self.stats_start(with_game=True)
        if self.on_start:
            self.on_start()
        return {"started": True, "message": ""}

    def status(self, asked=None):
        fake = self.fake or (asked if self.testing and asked in FAKES else None)
        if fake:
            return self.faked(fake)
        self.tick()
        if self.child is not None:
            phase, line = self.phase()
            return {"state": "running", "phase": phase, "line": line, "seconds": int(time.time() - self.started),
                    "command": self.command, "last": None, "stats": self.stats_open(), "closing": self.closing()}
        state = "external" if self.external() else "ready"
        if state == "ready":
            self.close_asked = self.forced = 0.0
        return {"state": state, "phase": "", "line": "", "seconds": 0, "command": "", "last": self.last,
                "stats": self.stats_open(), "closing": self.closing() if state == "external" else "no"}

    def close_game(self, asked=None):
        """Closes the game as its window's close button would. {"force": True}
        ends its process instead, for a game that did not answer."""
        force = isinstance(asked, dict) and asked.get("force") is True
        if self.dry_run or self.testing or self.fake:
            # A test closes nothing.
            return {"asked": True, "message": "A test: nothing was closed."}
        pids = self.gui.game_pids()
        if not pids:
            return {"asked": False, "message": "The game is not running."}
        now = time.time()
        if force:
            # Asked to end; a second time, some seconds later, ended.
            how = signal.SIGKILL if self.forced and now - self.forced >= FORCE_AGAIN else signal.SIGTERM
            for pid in pids:
                try:
                    os.kill(pid, how)
                except OSError:
                    pass
            self.forced = now
            self.close_asked = self.close_asked or now
            return {"asked": True, "message": ""}
        windows = 0
        try:
            done = subprocess.run([sys.executable, "-I", CLOSER] + [str(pid) for pid in pids],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, timeout=5)
            windows = int(json.loads(done.stdout)["asked"])
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            pass
        if not windows:
            # Nothing to ask (it is still starting, or shows no window): only stopping it is left.
            self.close_asked = now - STUCK_AFTER
            return {"asked": False, "message": "The game has no window to close yet."}
        self.close_asked = now
        return {"asked": True, "message": ""}

    def closing(self):
        """Where a close is: "no", "asked", "stuck" (it did not answer in time)
        or "gone" (the game left, its launcher is writing the session)."""
        if not self.close_asked:
            return "no"
        if not self.gui.game_pids():
            return "gone"
        return "stuck" if time.time() - self.close_asked >= STUCK_AFTER else "asked"

    def sessions(self, _=None):
        rows = [dict(zip(self.gui.SESSION_COLS, row)) for row in self.gui.read_sessions() if row]
        return list(reversed(rows))

    def open_sessions(self, _=None):
        os.makedirs(self.gui.SESSIONS, exist_ok=True)
        return self.open(self.gui.SESSIONS)

    def open_log(self, _=None):
        return self.open(LOG) if os.path.exists(LOG) else False

    def copy(self, text):
        if self.copy_text and isinstance(text, str):
            self.copy_text(text)
            return True
        return False

    # The stats window

    def stats(self, asked=None):
        """{"auto": open it with Play, "open": one is open now}; asked may set either."""
        asked = asked if isinstance(asked, dict) else {}
        if isinstance(asked.get("auto"), bool):
            self.settings({"stats_auto": asked["auto"]})
        if asked.get("open") is True and not self.stats_open():
            self.stats_start(with_game=False)
        elif asked.get("open") is False:
            self.stats_stop()
        return {"auto": bool(self.settings().get("stats_auto")), "open": self.stats_open()}

    def settings(self, change=None):
        if not self.persist:
            # A test: the user's settings are neither read nor written.
            self.kept.update(change or {})
            return self.kept
        try:
            with open(SETTINGS, encoding="utf-8") as saved:
                kept = json.load(saved)
            kept = kept if isinstance(kept, dict) else {}
        except (OSError, ValueError):
            kept = {}
        if change:
            kept.update(change)
            try:
                os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
                with open(SETTINGS + ".tmp", "w", encoding="utf-8") as out:
                    json.dump(kept, out)
                os.replace(SETTINGS + ".tmp", SETTINGS)
            except OSError:
                pass
        return kept

    def stats_start(self, with_game):
        if self.dry_run or self.testing or self.fake:
            # No window in a test: only what the page would be told.
            self.stats_pretend = True
            return
        try:
            self.stats_child = subprocess.Popen(
                [sys.executable, STATS] + (["--with-game"] if with_game else []), cwd=HERE,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            self.stats_with_game = with_game
        except OSError:
            self.stats_child = None

    def stats_holder(self):
        """The pid of an open stats window (this app's or not), or None."""
        try:
            with open(STATS_LOCK, "r+", encoding="ascii") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return int(lock.read().strip() or 0) or None
                fcntl.flock(lock, fcntl.LOCK_UN)
        except (OSError, ValueError):
            pass
        return None

    def stats_open(self):
        if self.stats_pretend:
            return True
        if self.stats_child is not None:
            if self.stats_child.poll() is None:
                return True
            self.stats_child = None
        return self.stats_holder() is not None

    def stats_stop(self):
        if self.dry_run or self.testing or self.fake:
            # A test closes no window either: one the user has open stays.
            self.stats_pretend = False
            return
        if self.stats_child is not None and self.stats_child.poll() is None:
            self.stats_child.terminate()
        else:
            # One opened another way (a terminal, an earlier run of this app).
            pid = self.stats_holder()
            if pid:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
        self.stats_child = None

    # The game

    def running(self):
        return self.child is not None and self.child.poll() is None

    def tick(self):
        """Notices the game closing. True when it just did."""
        if self.child is None:
            return False
        code = self.child.poll()
        if code is None:
            return False
        self.child = None
        self.close_asked = self.forced = 0.0
        if self.stats_with_game:
            # Opened with Play: it goes with the game (only that one).
            self.stats_with_game = False
            if self.stats_child is not None and self.stats_child.poll() is None:
                self.stats_child.terminate()
            self.stats_child = None
        new = [row for row in self.gui.read_sessions() if row and row[0] not in self.before]
        if new:
            self.last = {"kind": "session", "code": code, "row": dict(zip(self.gui.SESSION_COLS, new[-1])),
                         "minutes": round((time.time() - self.started) / 60, 1)}
        else:
            # A launcher that gave up says why in its last line (a part of the
            # setup that is missing, mostly).
            line = self.phase()[1] if code else ""
            if line.startswith("victory-play-coasting: no ") and os.path.exists(os.path.join(HERE, "setup", "setup.sh")):
                line += ". What is missing: setup/setup.sh check"
            self.last = {"kind": "closed", "code": code, "row": None, "line": line,
                         "minutes": round((time.time() - self.started) / 60, 1)}
        if self.on_end:
            self.on_end(self.last)
        return True

    def external(self):
        """A game this window did not start (asked every two seconds at most)."""
        when, seen = self.external_seen
        if time.time() - when >= 2:
            seen = self.gui.game_running()
            self.external_seen = (time.time(), seen)
        return seen

    def phase(self):
        """Where a play is: ("starting" | "preparing" | "playing", the launcher's last line)."""
        if self.in_game:
            return "playing", ""
        head, tail = b"", b""
        try:
            with open(LOG, "rb") as log:
                head = log.read(4096)
                size = log.seek(0, os.SEEK_END)
                log.seek(max(0, size - 16384))
                tail = log.read()
        except OSError:
            pass
        if self.session_dir is None:
            found = re.search(rb"^session: (.+)$", head, re.M)
            if found:
                self.session_dir = found.group(1).decode("utf-8", "replace").strip()
        if self.session_dir:
            try:
                # The first frame the title presented.
                self.in_game = os.path.getsize(os.path.join(self.session_dir, "frames.csv")) > 0
            except OSError:
                pass
            if self.in_game:
                return "playing", ""
        text = ANSI.sub("", tail.decode("utf-8", "replace"))
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        line = lines[-1] if lines else ""
        # A log line: its message, without the time and the module.
        line = re.sub(r"^\S+Z\s+\w+\s+\S+:\s*", "", line)[:160]
        making = re.findall(r"(\d+) to make", text)
        ready = "native pipelines on disk" in text.rsplit(" to make", 1)[-1] if making else True
        if making and int(making[-1]) > 0 and not ready:
            return "preparing", line
        return "starting", line

    def open(self, path):
        try:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return False
        return True

    def faked(self, fake):
        base = {"state": "ready", "phase": "", "line": "", "seconds": 0, "command": "", "last": None,
                "stats": self.stats_open(), "closing": "no"}
        if fake in ("closing", "stuck", "gone"):
            return {**base, "state": "running", "phase": "playing", "seconds": 1754, "command": "./coast-main.sh",
                    "closing": "asked" if fake == "closing" else fake}
        if fake == "running":
            return {**base, "state": "running", "phase": "playing", "seconds": 1754, "command": "./coast-main.sh"}
        if fake == "starting":
            return {**base, "state": "running", "phase": "preparing", "seconds": 42, "command": "./coast-main.sh",
                    "line": "94230 pipelines known, 91002 made before (adcbcdcfc3a2f58b), 0 bad; 3228 to make, 10 processes"}
        if fake == "external":
            return {**base, "state": "external"}
        if fake == "session":
            rows = self.sessions()
            return {**base, "last": {"kind": "session", "code": 0, "row": rows[0] if rows else None, "minutes": 1.4}}
        return base


def serve(bridge, port):
    """The page and its calls over 127.0.0.1, for a browser (nothing leaves this machine)."""

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, kind, body):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/":
                try:
                    with open(INDEX, "rb") as page:
                        self.send(200, "text/html; charset=utf-8", page.read())
                except OSError:
                    self.send(500, "text/plain", b"no built page: npm run build in the launcher's ui folder")
            elif path in ("/background", "/mark") and (background() if path == "/background" else mark()):
                found = background() if path == "/background" else mark()
                with open(found, "rb") as picture:
                    self.send(200, KINDS[found.rsplit(".", 1)[1]], picture.read())
            else:
                self.send(404, "text/plain", b"not found")

        def do_POST(self):
            if self.path != "/bridge":
                self.send(404, "text/plain", b"not found")
                return
            try:
                request = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
                answer = {"ok": True, "value": bridge.call(request.get("method"), request.get("args"))}
            except Exception as error:  # the page shows it
                answer = {"ok": False, "error": f"{type(error).__name__}: {error}"}
            self.send(200, "application/json", json.dumps(answer).encode())

        def log_message(self, *_):
            pass

    bridge.background_url = "/background"
    bridge.mark_url = "/mark"
    bridge.testing = True
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def selfcheck():
    """With no window and no game: the page's calls answer, a choice survives
    the trip to the page and back, and Play would run the checked command."""
    bridge = Bridge(dry_run=True, persist=False)
    gui = bridge.gui
    settings_before = os.stat(SETTINGS).st_mtime_ns if os.path.exists(SETTINGS) else None
    first = bridge.call("init")
    assert first["builds"][0]["key"] == gui.STARRED and first["builds"][0]["starred"], "the starred build is first"
    assert json.loads(json.dumps(first)) == first, "init is plain data"
    count = 0
    for number, choice in enumerate(gui.every_choice()):
        if number % 97:
            continue
        count += 1
        sent = json.loads(json.dumps(choice))
        answer = bridge.call("describe", sent)
        assert answer["choice"] == choice, f"the choice changed on its way: {choice}"
        assert answer["described"]["command"] == gui.shown(choice), f"another command: {choice}"
        env, script = gui.command(choice)
        assert answer["described"]["env"] == env and answer["described"]["script"] == script
        assert os.access(os.path.join(HERE, script), os.X_OK), f"no launcher {script}"
        offered = answer["described"]["offered"]
        for name in answer["described"]["why"]:
            on = offered[name + "_choice"] if name + "_choice" in offered else offered[name]
            assert on is False, f"a reason for an option that is on: {name}"
        for name in ("output", "console", "preset", "scale", "framegen", "rt", "mouse", "fullscreen", "prepare",
                     "session"):
            on = offered[name + "_choice"] if name + "_choice" in offered else offered[name]
            assert on or name in answer["described"]["why"], f"greyed with no reason: {name}"
    assert bridge.call("status")["state"] in ("ready", "external")
    assert isinstance(bridge.call("sessions"), list)
    # Builds added and removed: in a test, for this run only (no list file, no link).
    import tempfile
    listed_before = os.stat(gui.USER_BUILDS).st_mtime_ns if os.path.exists(gui.USER_BUILDS) else None
    keys_before = [row["key"] for row in first["builds"]]
    assert set(first["brand"]) == {"name", "long", "mark"} and first["brand"]["name"], "the app has a name"
    assert all(row["steps"].count("\n") == 2 for row in first["catalog"]), "three steps for each listed tree"
    with tempfile.TemporaryDirectory() as folder:
        tree = os.path.join(folder, "A Tree")
        os.makedirs(os.path.join(tree, "apps", "victory"))
        open(os.path.join(tree, "Cargo.toml"), "w").close()
        answer = bridge.call("builds", {"op": "add", "folder": folder})
        assert not answer["ok"] and [row["key"] for row in answer["builds"]] == keys_before, "a folder with no tree was added"
        answer = bridge.call("builds", {"op": "add", "folder": tree, "choice": first["choice"]})
        assert answer["ok"] and answer["choice"]["build"] == "add-a-tree" and answer["builds"][-1]["added"], answer["message"]
        assert "Not built yet" in answer["message"] and answer["described"]["env"]["COASTING_TREE"] == "a-tree"
        assert not os.path.lexists(os.path.join(HERE, "coasting", "a-tree")), "a test made a link"
        played = bridge.call("play", answer["choice"])
        assert not played["started"] and "no victory.exe" in played["message"], "a tree not built would be started"
        assert not bridge.call("builds", {"op": "remove", "key": gui.STARRED})["ok"], "the starred build was removed"
        answer = bridge.call("builds", {"op": "remove", "key": "add-a-tree", "choice": answer["choice"]})
        assert answer["ok"] and answer["choice"]["build"] == gui.STARRED and os.path.isdir(tree), "removing an added build"
        other = next((key for key in keys_before if key != gui.STARRED), None)
        if other:
            answer = bridge.call("builds", {"op": "remove", "key": other})
            assert answer["ok"] and [row["key"] for row in answer["hidden"]] == [other], "hiding a build"
            answer = bridge.call("builds", {"op": "restore"})
            assert answer["ok"] and not answer["hidden"], "showing the hidden builds"
        assert [row["key"] for row in bridge.call("builds")["builds"]] == keys_before, "the list is not as it was"
        assert not bridge.call("builds", {"op": "pick"})["ok"], "a folder dialog with no window"
    listed_after = os.stat(gui.USER_BUILDS).st_mtime_ns if os.path.exists(gui.USER_BUILDS) else None
    assert listed_before == listed_after, "a test wrote the list of builds"
    assert os.access(STATS, os.X_OK), "no stats.py"
    assert os.access(CLOSER, os.X_OK), "no closer.py"
    assert bridge.call("status")["closing"] == "no"
    for how in (None, {"force": True}):
        assert bridge.call("close_game", how) == {"asked": True, "message": "A test: nothing was closed."}
    assert bridge.close_asked == 0 and bridge.forced == 0, "a test asked a game to close"
    was = bridge.stats_holder() is not None
    assert first["stats"] == {"auto": False, "open": was}, "the stats window starts off"
    assert bridge.call("stats", {"auto": True}) == {"auto": True, "open": was}
    assert bridge.call("stats", {"open": True})["open"] is True and bridge.stats_child is None, "a test opens no window"
    assert bridge.call("status")["stats"] is True
    assert bridge.call("stats", {"open": False, "auto": False}) == {"auto": False, "open": was}
    assert (os.stat(SETTINGS).st_mtime_ns if os.path.exists(SETTINGS) else None) == settings_before, \
        "a test wrote the user's settings"
    try:
        bridge.call("nothing")
    except ValueError:
        pass
    else:
        raise AssertionError("an unknown call was answered")
    assert bridge.gui.clean({"build": "x", "output": 3, "consoles": []}) == gui.clean(None), "a bad choice is the default"
    print(f"selfcheck: {count} choices through the bridge, 0 problems", file=sys.stderr)
    return True
