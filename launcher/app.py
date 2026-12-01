#!/usr/bin/env python3
"""The launcher as a window of its own.

    app.py                 the window
    app.py --selfcheck     the page's calls, with no window and no game
    app.py --serve 8791    the page for a browser, at http://127.0.0.1:8791/
    app.py --dry-run       Play prints the command and starts nothing
    app.py --snapshot F    draws the page, saves it as F (a PNG), and ends
    app.py --dev           the web inspector (right click, Inspect Element)

The page (ui, React, built into ui/dist/index.html) is shown by the system's
WebKit in a GTK 4 window; it asks bridge.py, which asks victory-gui.py in the
folder above. The old window is still ./victory-gui.py. Installed by install.sh.
The app's name, as installed: bridge.brand().
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import bridge as bridges  # noqa: E402

NAMES = bridges.brand()
NAME = NAMES["name"]
APP_ID = NAMES["id"]
INSTALL = os.path.join(os.path.dirname(os.path.realpath(__file__)), "install.sh")
PROFILE_STEP = (f"{INSTALL} --profile | sudo tee /etc/apparmor.d/{NAMES['profile']} >/dev/null"
                f" && sudo apparmor_parser -r /etc/apparmor.d/{NAMES['profile']}")


def sandbox_works():
    """WebKit keeps the page's process in a bubblewrap sandbox and ends the app
    when it cannot make one. Ubuntu 24.04's AppArmor lets only a program with a
    profile make one (kernel.apparmor_restrict_unprivileged_userns=1); this
    app's profile is what "install.sh --profile" prints."""
    try:
        return subprocess.run(["bwrap", "--ro-bind", "/", "/", "--unshare-user", "true"],
                              capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def blocked_app():
    """In place of a crash: what is missing, the one command that adds it, and
    the way to the old window. No WebKit here."""
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, Gtk

    class App(Adw.Application):
        def __init__(self):
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

        def do_activate(self):
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            window = Adw.ApplicationWindow(application=self, title=NAME)
            window.set_default_size(760, 520)
            window.set_icon_name(APP_ID)
            page = Adw.StatusPage(
                icon_name="dialog-password-symbolic", title="One step left",
                description="Ubuntu lets only apps with an AppArmor profile start the sandbox this window's "
                            "page runs in. This command adds the profile for this app (it asks for your "
                            f"password); then start {NAME} again.")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            step = Gtk.Label(label=PROFILE_STEP, selectable=True, wrap=True, xalign=0)
            step.add_css_class("monospace")
            step.set_max_width_chars(72)
            box.append(step)
            buttons = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
            copy = Gtk.Button(label="Copy the command")
            copy.add_css_class("suggested-action")
            copy.add_css_class("pill")
            copy.connect("clicked", lambda *_: Gdk.Display.get_default().get_clipboard().set(PROFILE_STEP))
            old = Gtk.Button(label="Open the old window")
            old.add_css_class("pill")
            old.connect("clicked", self.old_window)
            buttons.append(copy)
            buttons.append(old)
            box.append(buttons)
            page.set_child(box)
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            outer.append(Adw.HeaderBar())
            page.set_vexpand(True)
            outer.append(page)
            window.set_content(outer)
            window.present()

        def old_window(self, *_):
            subprocess.Popen([bridges.LAUNCHER], cwd=bridges.HERE, start_new_session=True)
            self.quit()

    return App().run([sys.argv[0]])


def window_app(args):
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    gi.require_version("WebKit", "6.0")
    gi.require_version("JavaScriptCore", "6.0")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit
    from gi.repository import JavaScriptCore as JSC

    page = GLib.filename_to_uri(bridges.INDEX)

    class App(Adw.Application):
        def __init__(self):
            # A picture of the page is its own run: it must not wake a window already open.
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE if args.snapshot
                             else Gio.ApplicationFlags.DEFAULT_FLAGS)
            self.window = None
            self.view = None
            testing = bool(args.snapshot)
            self.bridge = bridges.Bridge(dry_run=args.dry_run, persist=not (args.dry_run or testing),
                                         fake=args.fake)

        def do_activate(self):
            if self.window is not None:
                self.window.present()
                return
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            self.window = Adw.ApplicationWindow(application=self, title=NAME)
            self.window.set_default_size(1280, 800)
            self.window.set_size_request(1040, 680)
            self.window.set_icon_name(APP_ID)

            manager = WebKit.UserContentManager()
            manager.register_script_message_handler_with_reply("bridge", None)
            manager.connect("script-message-with-reply-received::bridge", self.asked)
            settings = WebKit.Settings()
            settings.set_enable_developer_extras(args.dev)
            settings.set_default_charset("utf-8")
            self.view = WebKit.WebView(user_content_manager=manager, settings=settings)
            colour = Gdk.RGBA()
            colour.parse("#0a0c11")
            self.view.set_background_color(colour)
            self.view.connect("decide-policy", self.policy)
            self.view.connect("context-menu", lambda *_: not args.dev)
            if args.snapshot:
                self.view.connect("load-changed", self.loaded)

            # No title bar: the page draws to the top edge. A strip over it
            # moves the window, and the close/minimise buttons sit in its corner.
            overlay = Gtk.Overlay()
            overlay.set_child(self.view)
            handle = Gtk.WindowHandle()
            handle.set_child(Gtk.Box())
            handle.set_valign(Gtk.Align.START)
            handle.set_size_request(-1, 40)
            overlay.add_overlay(handle)
            controls = Gtk.WindowControls(side=Gtk.PackType.END)
            controls.set_halign(Gtk.Align.END)
            controls.set_valign(Gtk.Align.START)
            controls.set_margin_top(6)
            controls.set_margin_end(8)
            overlay.add_overlay(controls)
            self.window.set_content(overlay)

            self.bridge.copy_text = lambda text: Gdk.Display.get_default().get_clipboard().set(text)
            self.bridge.pick_folder = self.pick_folder
            self.bridge.on_start = self.game_started
            self.bridge.on_end = self.game_ended
            GLib.timeout_add_seconds(1, self.tick)
            if not os.path.exists(bridges.INDEX):
                self.view.load_plain_text(f"No built page ({bridges.INDEX}): npm run build in the ui folder.")
            else:
                self.view.load_uri(page)
            self.window.present()

        def asked(self, _manager, value, reply):
            try:
                request = json.loads(value.to_string())
                answer = {"ok": True, "value": self.bridge.call(request.get("method"), request.get("args"))}
            except Exception as error:  # the page shows it
                answer = {"ok": False, "error": f"{type(error).__name__}: {error}"}
            reply.return_value(JSC.Value.new_string(value.get_context(), json.dumps(answer)))
            return True

        def pick_folder(self, done=None):
            """The folder dialog for "Add a build". The page asked and has its
            answer already; the folder picked reaches it as an event."""
            dialog = Gtk.FileDialog(title="The build's folder (the one with Cargo.toml)", modal=True)
            trees = os.path.join(bridges.HERE, "coasting")
            if os.path.isdir(trees):
                dialog.set_initial_folder(Gio.File.new_for_path(trees))

            def picked(dialog, result):
                try:
                    path = dialog.select_folder_finish(result).get_path()
                except GLib.Error:
                    path = None  # closed with nothing picked
                if path:
                    self.view.evaluate_javascript(
                        f"window.dispatchEvent(new CustomEvent('launcher-folder', {{detail: {json.dumps(path)}}}))",
                        -1, None, None, None, None, None)
                if done:
                    done(path)

            dialog.select_folder(self.window, None, picked)
            return dialog

        def policy(self, _view, decision, kind):
            # Only the page itself: nothing here goes to the network.
            if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
                uri = decision.get_navigation_action().get_request().get_uri() or ""
                if uri.split("#", 1)[0] != page:
                    decision.ignore()
                    return True
            return False

        def tick(self):
            self.bridge.tick()
            return True

        def game_started(self):
            # Out of the game's way; the page stops its animation when hidden.
            GLib.timeout_add(1500, lambda: (self.window.minimize(), False)[1])

        def game_ended(self, last):
            self.window.present()
            self.view.evaluate_javascript("window.dispatchEvent(new Event('launcher-wake'))", -1, None, None, None,
                                          None, None)
            row = last.get("row")
            note = Gio.Notification.new(NAME)
            if row:
                note.set_body(f"Session: {row.get('avg')} fps average, {row.get('low10')} fps 10% low, "
                              f"{row.get('world_min')} min in the world.")
            elif last.get("code"):
                note.set_body(f"The launcher ended with code {last['code']}.")
            else:
                note.set_body("The game closed.")
            self.send_notification("session", note)

        def loaded(self, _view, event):
            if event == WebKit.LoadEvent.FINISHED:
                GLib.timeout_add(2500, self.snapshot)

        def snapshot(self):
            def done(view, result):
                try:
                    view.get_snapshot_finish(result).save_to_png(args.snapshot)
                    print(f"saved {args.snapshot}", file=sys.stderr)
                except GLib.Error as error:
                    print(f"no snapshot: {error.message}", file=sys.stderr)
                self.quit()

            self.view.get_snapshot(WebKit.SnapshotRegion.VISIBLE, WebKit.SnapshotOptions.NONE, None, done)
            return False

    return App().run([sys.argv[0]])


def main():
    parser = argparse.ArgumentParser(description=f"The {NAME} launcher window.")
    parser.add_argument("--selfcheck", action="store_true")
    parser.add_argument("--serve", type=int, metavar="PORT")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--snapshot", metavar="FILE")
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--fake", choices=bridges.FAKES,
                        help="show a state without a game (for pictures of the page)")
    args = parser.parse_args()
    if args.selfcheck:
        return 0 if bridges.selfcheck() else 1
    if args.serve:
        # For a look in a browser: Play starts nothing, the saved choice is not touched.
        bridges.serve(bridges.Bridge(dry_run=True, persist=False, fake=args.fake), args.serve)
        return 0
    if not sandbox_works():
        print(f"{NAMES['command']}: no sandbox for the page (AppArmor). Once:\n  {PROFILE_STEP}", file=sys.stderr)
        return blocked_app()
    return window_app(args)


if __name__ == "__main__":
    sys.exit(main())
