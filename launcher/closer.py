#!/usr/bin/env python3
"""Asks the windows of some processes to close, as their close button would.

    closer.py PID [PID ...]

Each window those processes own that is on screen or minimised, and that
takes the request, gets a WM_DELETE_WINDOW message: what the window manager
sends for the close button and Alt+F4. Wine turns it into the close command the game's build handles,
so the game ends the way it does when its window is closed. No process is
signalled here.

Prints {"windows": seen, "asked": sent}. Run as a program of its own (the
launcher does): an X error then ends this, not the launcher.

    closer.py --list PID [PID ...]     only says which windows it would ask
    closer.py --any PID [PID ...]      windows not shown too (for the check)
"""
import ctypes
import ctypes.util
import json
import os
import sys

CLIENT_MESSAGE = 33
VIEWABLE = 2
ICONIC = 3
ANY_TYPE = 0


class Attributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int), ("visual", ctypes.c_void_p),
                ("root", ctypes.c_ulong), ("c_class", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int),
                ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong),
                ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong), ("map_installed", ctypes.c_int),
                ("map_state", ctypes.c_int), ("all_event_masks", ctypes.c_long),
                ("your_event_mask", ctypes.c_long), ("do_not_propagate_mask", ctypes.c_long),
                ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p)]


class ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]


class Event(ctypes.Union):
    # An XEvent is 24 longs, whatever it holds.
    _fields_ = [("message", ClientMessage), ("pad", ctypes.c_long * 24)]


def library():
    x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x.XDefaultRootWindow.restype = ctypes.c_ulong
    x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XFree.argtypes = [ctypes.c_void_p]
    x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                             ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
                             ctypes.POINTER(ctypes.c_uint)]
    x.XGetWindowProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long,
                                     ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                     ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong))]
    x.XGetWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Attributes)]
    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long,
                             ctypes.POINTER(Event)]
    return x


# A window may go while it is looked at: that is an error to skip, not to die of.
QUIET = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda display, error: 0)


def numbers(x, display, window, name):
    """A window property made of 32-bit items (process number, atoms), as a list."""
    kind, form = ctypes.c_ulong(), ctypes.c_int()
    count, left = ctypes.c_ulong(), ctypes.c_ulong()
    data = ctypes.POINTER(ctypes.c_ulong)()
    if x.XGetWindowProperty(display, window, name, 0, 64, 0, ANY_TYPE, ctypes.byref(kind), ctypes.byref(form),
                            ctypes.byref(count), ctypes.byref(left), ctypes.byref(data)) != 0:
        return []
    try:
        # Format 32 comes back as C longs.
        return [data[i] for i in range(count.value)] if form.value == 32 and data else []
    finally:
        if data:
            x.XFree(data)


def children(x, display, window):
    root, parent, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
    found = ctypes.POINTER(ctypes.c_ulong)()
    if not x.XQueryTree(display, window, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(found),
                        ctypes.byref(count)):
        return []
    try:
        return [found[i] for i in range(count.value)]
    finally:
        if found:
            x.XFree(found)


def shown(x, display, window, state):
    """On screen, or minimised (the window manager's WM_STATE says so)."""
    seen = Attributes()
    if x.XGetWindowAttributes(display, window, ctypes.byref(seen)) and seen.map_state == VIEWABLE:
        return True
    return numbers(x, display, window, state)[:1] == [ICONIC]


def close(pids, send=True, hidden=False, name=None):
    """Asks those processes' windows to close. (windows of theirs seen, asked)."""
    x = library()
    display = x.XOpenDisplay((name or os.environ.get("DISPLAY") or ":0").encode())
    if not display:
        return 0, 0
    x.XSetErrorHandler(QUIET)
    try:
        owner = x.XInternAtom(display, b"_NET_WM_PID", 0)
        protocols = x.XInternAtom(display, b"WM_PROTOCOLS", 0)
        delete = x.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
        state = x.XInternAtom(display, b"WM_STATE", 0)
        wanted, seen, asked = set(pids), 0, 0
        todo = [x.XDefaultRootWindow(display)]
        while todo:
            window = todo.pop()
            todo.extend(children(x, display, window))
            if not wanted.intersection(numbers(x, display, window, owner)):
                continue
            seen += 1
            if delete not in numbers(x, display, window, protocols):
                continue
            if not hidden and not shown(x, display, window, state):
                continue
            asked += 1
            if not send:
                continue
            event = Event()
            event.message.type = CLIENT_MESSAGE
            event.message.window = window
            event.message.message_type = protocols
            event.message.format = 32
            event.message.data[0] = delete
            event.message.data[1] = 0  # CurrentTime
            x.XSendEvent(display, window, 0, 0, ctypes.byref(event))
        x.XSync(display, 0)
        return seen, asked
    finally:
        x.XCloseDisplay(display)


def main(argv):
    flags = {word for word in argv if word.startswith("--")}
    try:
        pids = [int(word) for word in argv if not word.startswith("--")]
    except ValueError:
        pids = []
    if not pids or flags - {"--list", "--any"}:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    seen, asked = close(pids, send="--list" not in flags, hidden="--any" in flags)
    print(json.dumps({"windows": seen, "asked": asked}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
