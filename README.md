# VXALL: VIctory xmem AMD Linux Launcher

A launcher window for the [VIctory-xmem](https://github.com/lobomfz/VIctory-xmem)
emulator on Linux with an AMD Radeon card, together with the scripts that set
the whole thing up and start it.

![The launcher's main view](docs/main.png)

- Pick the resolution, console detail, upscaler, render scale and ray tracing
  with buttons; the window shows the size the game will render at and the
  exact command it will run.
- Keep several builds of the emulator side by side: add one from a folder,
  remove it again, and see a short list of trees on the web worth trying.
- Every play is a session: its frame rate (average, 10% low, median, hitches)
  is shown when the game closes and kept in a table.
- A small stats window (frame rate, frame times, card and processor load) can
  float over the game or sit on a second screen.
- A button closes the game, which helps when it runs borderless full screen.

**This repository has no game files and does not tell you where to get any.**
You need your own dump of the title.

## Status

Everything here was written on, and for, one machine: Ubuntu 24.04, kernel
6.17, Ryzen 9 5950X, Radeon RX 7900 XTX, GNOME on Wayland. On that machine the
starred build plays at about 35 fps at 1080p (bench, ray tracing off).

- The setup script has **never been run from zero**: it was written from the
  records of that machine and its `check` agrees with what is there. Read
  [setup/SETUP.md](setup/SETUP.md), "Tested / not tested", before relying on it.
- Other cards, processors and distributions were not tried.
- In the window, "Add a build" was checked with stand-in folders and off
  screen; no added build has been played yet.
- The package was built and checked unpacked, and its dependencies resolve
  on that machine; it has not been installed on a clean system yet.

Reports of what happens elsewhere are welcome.

## What you need

| | |
|---|---|
| System | Ubuntu 24.04 (64-bit) |
| Card | AMD Radeon on the kernel's `amdgpu` driver |
| The title | your own dump: the folder that holds `shaders.rpf` and `game_scarlett_master.exe` |
| Disk | about 7 GB for the setup, then about 6 to 17 GB of caches made by the game |
| sudo | once with the package (`apt install`); from a clone twice: packages, and one AppArmor profile for the window |

## Install

There are two ways; both end with the same folder of scripts and the same
window. The package is the short one.

### With the package (Ubuntu 24.04)

Download `vxall_0.4.2-1_all.deb` from the
[releases](https://github.com/jaudo/VXALL/releases), then:

```sh
sudo apt install ./vxall_0.4.2-1_all.deb
vxall setup check                       # what is here and what is missing; changes nothing
vxall setup all /path/to/your/dump      # downloads and builds the setup, in stages
vxall run coast-main.sh shaders         # once: translates the title's shaders (no window)
vxall run coast-main.sh prepare         # once: builds every pipeline (no window, several GB)
```

Then start **VXALL** from the app grid, or `vxall` in a terminal.

- The package installs what the window needs, the compilers and headers the
  setup builds with (`--no-install-recommends` leaves them out),
  the entry in the app grid, and an AppArmor profile, `/etc/apparmor.d/vxall`.
  The profile does for this app what Ubuntu's own `/etc/apparmor.d/epiphany`
  does for its browser: it gives the program a name and allows it user
  namespaces, which WebKit needs for the sandbox its page runs in.
- The setup, the caches and your sessions need a folder of yours:
  `~/.local/share/vxall`, or the full path in the first line of
  `~/.config/vxall/folder` when home is too small (about 7 GB for the setup,
  6 to 17 GB of caches). `vxall --folder` prints it. Where the rest of this
  page says `./coast-main.sh` or `setup/setup.sh`, that is inside this
  folder, or `vxall run coast-main.sh` and `vxall setup`.
- `sudo apt remove vxall` takes the program out (`purge` also the profile's
  file). The folder stays: delete it yourself to free the room.

What the setup downloads and builds is described under "From a clone" below
and in [setup/SETUP.md](setup/SETUP.md).

### From a clone

#### 1. The setup

```sh
git clone https://github.com/jaudo/VXALL vxall && cd vxall
setup/setup.sh check                    # what is here and what is missing; changes nothing
setup/setup.sh packages                 # prints the "sudo apt install" line for what is missing
setup/setup.sh all /path/to/your/dump   # the rest, in stages
./coast-main.sh shaders                 # once: translates the title's shaders (no window)
./coast-main.sh prepare                 # once: builds every pipeline (no window, several GB)
```

It downloads and builds, inside this folder only: the emulator's source at a
fixed commit with four small patches, Rust and the libraries to build it, a
copy of GE-Proton with a patched `wineserver`, Mesa's Radeon Vulkan driver
with the emulator's patch (the system's driver is not touched), and
vkd3d-proton. One step downloads Microsoft's C runtime and SDK libraries and
asks you to accept their licence first. What each stage fetches, makes, and
how to undo it: [setup/SETUP.md](setup/SETUP.md).

After it, `./coast-main.sh` starts the game without the window.

#### 2. The window

```sh
sudo apt install python3-gi python3-cairo gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 gir1.2-gtk-3.0
launcher/install.sh
```

`install.sh` writes three files under your home (a command `vxall`, the entry
in the app grid, the icon); `launcher/install.sh --remove` takes them out. The
app runs from this folder, so keep the folder where it is, or run `install.sh`
again after moving it.

On Ubuntu 24.04 one more step needs your password. The page is drawn by
WebKit, which keeps it in a sandbox, and AppArmor lets only programs with a
profile make one. `install.sh` prints the two lines:

```sh
launcher/install.sh --profile | sudo tee /etc/apparmor.d/vxall-launcher >/dev/null
sudo apparmor_parser -r /etc/apparmor.d/vxall-launcher
```

The profile does for this app what Ubuntu's own `/etc/apparmor.d/epiphany`
does for its browser: it gives the program a name and allows it user
namespaces. To undo: `sudo apparmor_parser -R /etc/apparmor.d/vxall-launcher`,
then `sudo rm /etc/apparmor.d/vxall-launcher`. Until the profile is loaded the
app opens on a window that says the same.

Then start **VXALL** from the app grid, or `vxall` in a terminal.

## Using it

- **Graphics**: resolution (720p to 4K), console detail (Series X or S),
  upscaler, render scale, ray tracing. An option the selected build does not
  have is greyed, with the reason beside it.
- **Display & input**: borderless full screen, the frame rate panel, keyboard
  and mouse look, the stats window and where it sits.
- **Builds**: the builds you have (below).
- **Sessions**: past plays with their frame rates.
- **Advanced**: prepare pipelines ahead, the launch script's output, the
  exact command with a Copy button.

Play starts the launch script and minimises the window; when the game closes
the window comes back with the session's figures. If the start fails (a part
of the setup missing, mostly), the card under Play shows the script's last
line.

### Builds

![The Builds tab](docs/builds.png)

A build is a folder with the emulator's source, built. The setup makes the
starred one (`coasting/main`). To try another tree beside it:

```sh
git clone https://github.com/lobomfz/VIctory-xmem coasting/newest
./coasting-build.sh newest
```

then **Builds → Add a build**, with that folder (any folder works; one
outside `coasting/` is linked there). An added build starts like the starred
one, with its own caches and session name, and offers the options its source
has. **Remove** forgets it; your folder stays. "Trees on the web" in the same
tab lists a few trees with those lines ready to copy; the list is
`launcher/catalog.json`, and additions to it are welcome.

Clone and build are yours to run in a terminal: the window does not download
or compile anything.

An added build runs with the driver and settings of the starred one. That
fits trees of the VIctory-xmem family at or near the commit the setup uses;
a tree that needs another driver patch may not start.

### Without the window

- `./coast-main.sh` plays; `COAST_RT=1 ./coast-main.sh` with ray tracing. The
  head of each script lists its settings.
- `./victory-gui.py` is a plain Tk window over the same choices
  (`sudo apt install python3-tk`); `./victory-gui.py --list` prints commands.
- `./victory-session.sh --all` lists the sessions.

### Your own name and pictures

The app's name, icon and artwork come from an optional folder
`launcher/brand/`, which this repository does not have (for the install from
a clone; the package always installs as VXALL):

| File | |
|---|---|
| `brand.json` | `{"name": "…", "long": "…", "id": "local.myname.Launcher", "command": "myname", "profile": "myname-launcher"}` |
| `keyart.webp` (or `.jpg`, `.png`) | the picture of the main view |
| `mark.webp` (or `.png`) | the small sign beside the name |
| `icon.png` | the app's icon (512 px) |

Run `launcher/install.sh` again after adding it. A picture at
`victory-data/launcher/background.jpg` replaces only the main view's.

## Working on it

- `launcher/app.py` is a GTK 4 / libadwaita window that shows one page through
  the system's WebKit; `launcher/bridge.py` answers the page; `victory-gui.py`
  is the one place a command is made. `launcher/stats.py` is the stats window
  (GTK 3), `launcher/closer.py` asks the game's window to close.
- The page is React and TypeScript in `launcher/ui`, built into the single
  file `launcher/ui/dist/index.html`, which is committed, so Node is only
  needed to change the page: `cd launcher/ui && npm install && npm run build`.
- Checks that open no window and start no game:
  `./victory-gui.py --check` (every combination of choices gives a valid
  command; it needs a built tree) and `launcher/app.py --selfcheck`.
  `launcher/app.py --dry-run` opens the window with a Play that only prints
  the command; `launcher/app.py --serve 8791` serves the page to a browser.
- `packaging/build-deb.sh` makes the package from the folder's files
  (`dpkg-deb` only, no root); `packaging/vxall` is its command.

## Thanks

The work that matters is theirs:
[lobomfz/VIctory-xmem](https://github.com/lobomfz/VIctory-xmem) (the emulator
tree and its Mesa patch),
[erry/coasting](https://codeberg.org/erry/coasting) and
[oguska/coasting](https://github.com/oguska/coasting),
[FiveNine/victory-proton](https://github.com/FiveNine/victory-proton) (the
`wineserver` patch),
[GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom),
[Mesa](https://mesa3d.org), and
[vkd3d-proton](https://github.com/HansKristian-Work/vkd3d-proton).

## Licence

The patches in `setup/patches` are under the GNU GPL v3, like the sources
they change.
