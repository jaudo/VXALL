# Full setup for `./coast-main.sh`

`setup/setup.sh` puts beside the launch scripts of this repository everything
the starred build (`./coast-main.sh`) needs: the emulator's source and its
build, the tools to build it, a patched copy of Proton, a patched Mesa Radeon
Vulkan driver, and three DLLs. It works in stages, each of which first looks
whether its work is already there.

It does **not** provide the game. You need your own dump of the title; the
`game` stage only makes a link to the folder you name.

Read "Tested / not tested" at the end before you rely on it: the script was
written from the records of one working machine and checked against that
machine, but it has **never been run from zero**.

## Requirements

| | |
|---|---|
| System | Ubuntu 24.04, 64-bit. Nothing else was tried. |
| Graphics card | AMD Radeon on the kernel's `amdgpu` driver. The one machine this ran on has an RX 7900 XTX. The driver built here is Mesa's Radeon Vulkan driver (RADV) for X11; under a Wayland session the game's window goes through XWayland (as on that machine, GNOME on Wayland). |
| Processor | Any 64-bit one. `coasting-build.sh` builds for `znver3` on AMD Zen 3 and newer (the only kind tried), for `x86-64-v3` on another processor with AVX2, and for the compiler's default otherwise; `COASTING_CPU=<name>` chooses another. |
| Driver on the system | No change. The patched driver is installed inside this folder and only the game is pointed at it. |
| sudo | Once, by you, for `apt install` (the `packages` stage prints the line). The script itself never runs sudo. |
| Disk | About 7 GB for what the stages make (table below), not counting xwin's download cache and Mesa's source archive (not measured). Then the game's own caches: one prepared set of pipelines is about 6 GiB, and the cache folder was about 17 GB after play on the test machine. Your dump is on top of that. |
| Network | Downloads listed per stage below, about 1.5 GB in archives plus git clones and Rust crates (the total was not measured). |
| Time | Measured on the test machine (16 cores, 32 threads): emulator build about 3 minutes; `./coast-main.sh shaders` 111 seconds; `./coast-main.sh prepare` about 5 minutes. Every other stage: unknown, not measured. Mesa, vkd3d-proton and the Wine server are each a build of some minutes. |

Sizes on the test machine: GE-Proton archive 0.5 GB and unpacked 1.4 GB (the
patched copy is hard links, no extra room); GE's source with Wine 0.8 GB and
its build 0.1 GB; Rust 1.0 GB; Microsoft's libraries 0.6 GB; vkd3d-proton's
source and build 0.2 GB; Mesa's source and build 0.5 GB; the emulator's build
0.6 GB; the Wine prefix 0.7 GB.

## In short

```sh
git clone https://github.com/jaudo/VXALL vxall && cd vxall
setup/setup.sh check                 # what is here, what is missing; changes nothing
setup/setup.sh packages              # prints the "sudo apt install" line for what is missing
setup/setup.sh all /path/to/your/dump
./coast-main.sh shaders              # once: translates the title's shaders
./coast-main.sh prepare              # once: builds every pipeline
./coast-main.sh                      # play
```

`all` stops at the first stage that fails; run it again after fixing the
cause and the finished stages are skipped. A single stage is
`setup/setup.sh <stage>`. Each build writes its whole output to
`victory-data/setup-logs/<step>.log`.

`check` prints one line per item, `present` or `MISSING`, with its path, and
ends with status 1 when something required is missing.

## The stages, in order

### 1. `packages` (nothing is downloaded)

Looks for the tools and development libraries the later stages call. When
something is missing it prints one `sudo apt install …` line, says what each
group is for, and stops. Groups: basic tools and the C compiler; `autoconf`,
`flex`, `bison` (Wine's server, Mesa); the MinGW cross compiler **with POSIX
threads** and `widl` (Wine's configure, vkd3d-proton); `glslang-tools`
(shaders compiled while building Mesa and vkd3d-proton); the X11/xcb, udev,
drm, zstd, zlib and expat headers Mesa's driver is built against; `clang-18`
and `llvm-18` (the C++ part of the emulator).

If your MinGW answers "Thread model: win32" under its plain name, the stage
makes links to the `-posix` compilers in `victory-data/toolchain/mingw-posix`
and uses those; no system setting is changed.

### 2. `tree`

- Downloads: `https://github.com/lobomfz/VIctory-xmem.git`, commit
  `cd811c1b5ce8ddc9854230e293e9d9d2df73b44c` only (a shallow fetch).
- Makes: `coasting/main`, on a branch `vxall-main`, with the four patches of
  `setup/patches/tree` applied by `git am` under a neutral author identity
  (your own git identity is not used).
- Skipped when the source is there, descends from that commit and carries the
  patches.

### 3. `toolchain` (all inside `victory-data/toolchain`)

- **Rust**: `rustup-init` from `https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init`
  (checked against the `.sha256` beside it, which only guards the transfer),
  installed with `RUSTUP_HOME` and `CARGO_HOME` inside `victory-data/toolchain`:
  nothing goes into your home folder or shell profile. Then the toolchain the
  tree's `rust-toolchain.toml` names (1.98.1) with the target
  `x86_64-pc-windows-msvc`, from Rust's servers.
- **Microsoft's C runtime and Windows SDK headers and libraries**, fetched
  from Microsoft's servers by `xwin` 0.10.0
  (`https://github.com/Jake-Shadle/xwin/releases/download/0.10.0/xwin-0.10.0-x86_64-unknown-linux-musl.tar.gz`,
  sha256 `d870eb4b…fc88`, the same pin as the tree's own setup). They are
  under Microsoft's licence: `https://go.microsoft.com/fwlink/?LinkId=2086102`.
  The stage shows that address and goes on only after you type `yes` at a
  terminal; otherwise nothing is fetched and the stage stops.
- **meson, ninja, mako, pyyaml, packaging** from PyPI into a Python venv
  (versions fixed to the ones the test machine has: 1.12.1, 1.13.2, 1.4.3,
  6.0.4, 26.4).
- **clang-cl**: if the system has clang 18 (`/usr/lib/llvm-18/bin/clang`),
  two links to it under the names `coasting-build.sh` looks for. Otherwise
  Ubuntu's `clang-18`, `libclang-common-18-dev` and `llvm-18` packages are
  downloaded with `apt-get download` and unpacked (not installed); that clang
  still needs the system's `libclang-cpp18` and `libllvm18`.

### 4. `proton`

- Downloads: `GE-Proton10-34.tar.gz` (about 500 MB, sha512 fixed in the
  script) from `https://github.com/GloriousEggroll/proton-ge-custom/releases/download/GE-Proton10-34/`;
  the same tag of `https://github.com/GloriousEggroll/proton-ge-custom.git`
  with its `wine` and `wine-staging` submodules (shallow), for the server's
  source.
- Makes: `victory-data/GE-Proton10-34` (as released, never changed) and
  `victory-data/GE-Proton10-34-victory`, a copy made of hard links in which
  two files are replaced, each written as a new file and moved into place:
  - `files/bin/wineserver`: built from GE's own Wine source, prepared by the
    Wine part of GE's own patch script, plus
    `setup/patches/wine/wineserver-views-rbtree.patch` (the server finds a
    memory view through a tree instead of walking a list). Configure and
    `make server/wineserver` only; the result is stripped.
  - `files/bin/wine`: a three-line script that starts `wine64`. The released
    file is the 32-bit loader, which needs a 32-bit C library; it is kept as
    `files/bin/wine.i386`.
- Not reproduced: see "Tested / not tested" about `ntdll.so`.

### 5. `mesa`

- Downloads: `https://archive.mesa3d.org/mesa-26.3.1.tar.xz` (sha256
  `4e4e438e…8961`). While configuring, meson itself fetches
  `libdrm-2.4.133` from `https://dri.freedesktop.org/libdrm/` (Ubuntu 24.04's
  libdrm is too old for this Mesa; it is linked in statically).
- Makes: `coasting/deps/mesa-src-latest` (source with the tree's own
  `coasting/main/patches/mesa.patch`, so `tree` comes first) and the driver
  alone, for X11, in `coasting/deps/mesa-inst-latest`.
- The system's Mesa is not touched; the launch script names this driver's
  manifest in `VK_DRIVER_FILES` for the game only.

### 6. `dlls`

- `victory-data/dlls/vkd3d-master/d3d12.dll` and `d3d12core.dll`: built from
  `https://github.com/HansKristian-Work/vkd3d-proton.git` at commit
  `71cae091b06571e51446cf2a937f0b04c237c04d` (with its submodules) by the
  MinGW cross compiler.
- `victory-data/dlls/d3dcompiler_47.dll`: Microsoft's shader compiler, the
  copy in Mozilla's `fxc2` repository, from the same address the tree's own
  setup uses
  (`https://raw.githubusercontent.com/mozilla/fxc2/9aba9b11079303d5577e0e3eb455f4d00f3b5946/dll/d3dcompiler_47.dll`,
  sha256 `4432bbd1…84f3`). It is Microsoft's file under Microsoft's terms.

### 7. `build`

Runs `./coasting-build.sh main`: `cargo build` of the emulator for
`x86_64-pc-windows-msvc`, profile `fast`, feature `diagnostics`. Cargo
downloads the crates named in the tree's `Cargo.lock` from crates.io. Result:
`coasting/main/target/x86_64-pc-windows-msvc/fast/victory.exe`; log:
`coasting/cargo-build-main.log`. The script refuses to build while the game
runs.

### 8. `prefix`

Runs the patched copy's `proton run cmd /c exit` once with
`STEAM_COMPAT_DATA_PATH` set to `proton-prefix`. Proton makes the Wine prefix
there and puts its own `dxgi.dll` in it, which the launch script asks for.
Steam does not have to be installed.

### 9. `game /path/to/your/dump`

Checks that the folder holds `shaders.rpf` and `game_scarlett_master.exe` and
makes the link `game` to it, beside the launch scripts. Nothing is copied or
changed in your folder. Instead of the link, the variable `VICTORY_GAME` can
name the folder, for this script and for `./coast-main.sh` alike.

### `fsr` (optional, never part of `all`)

Downloads AMD's own `amd_fidelityfx_upscaler_dx12.dll` from the FidelityFX
SDK 2.4.0 on GitHub
(`https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_upscaler_dx12.dll`,
sha256 `aad4fccc…cace`) into `victory-data/fidelityfx-2.4.0` and prints how
to name that folder when starting (`VICTORY_FIDELITYFX_DIR`, with
`VICTORY_FSR_4K=quality`). The launch script takes it by itself when it is
the only FidelityFX folder in `victory-data`.

What it does not do: the emulator tree's own `setup.sh fsr4` also fetches a
driver file (`amdxcffx64.dll`) from a third-party mirror, and community-made
FSR DLLs exist; this stage fetches neither, and this repository bundles
none. Whether FSR 4 runs on your card with AMD's file alone was not tested.

## After the stages

```sh
./coast-main.sh shaders    # 25,694 shaders, 111 s on the test machine; no window
./coast-main.sh prepare    # about 5 minutes, about 6 GiB; no window
./coast-main.sh
```

The launcher window is separate from this setup; on Ubuntu 24.04 it needs an
AppArmor step of its own, described in the README.

## Without sudo (how the test machine did it)

The machine this was written on had no sudo available during the work, so the
apt line above was **not run there**. The same Ubuntu packages were fetched
with `apt-get download` and unpacked with `dpkg -x`:

- into `victory-data/toolchain/sysroot`: `g++-mingw-w64-x86-64-posix
  gcc-mingw-w64-x86-64-posix gcc-mingw-w64-x86-64-posix-runtime
  gcc-mingw-w64-base binutils-mingw-w64-x86-64 mingw-w64-x86-64-dev
  mingw-w64-common mingw-w64-tools glslang-tools flex bison libfl2 libfl-dev`,
  then, in `sysroot/usr/bin`, links from the plain compiler names to the
  `-posix` ones;
- into `victory-data/toolchain/mesa-sysroot`: `libdrm-dev libx11-xcb-dev
  libxcb-dri3-dev libxcb-present-dev libxcb-sync-dev libxcb-xfixes0-dev
  libxcb-randr0-dev libxcb-keysyms1-dev libxshmfence-dev libudev-dev
  libpciaccess-dev libxcb-render0-dev libxcb-shape0-dev`, with their `.so`
  links pointed at the system's libraries and the `prefix` lines of their
  `.pc` files rewritten;
- clang as described under `toolchain`.

`victory-data/toolchain/env.sh` puts `sysroot/usr/bin` first on `PATH`, and
`setup.sh` adds `mesa-sysroot`'s pkg-config folders when they exist, so both
routes end at the same commands. `setup.sh` does not automate the unpacking
of the first two groups. The rest was already installed on that machine:
`build-essential autoconf pkg-config libx11-dev libxcb1-dev libxcb-shm0-dev
libxext-dev libxfixes-dev libxrandr-dev libxrender-dev libzstd-dev zlib1g-dev
libexpat1-dev libwayland-dev python3.12-venv libllvm18 libclang-cpp18`.

## Undo

Everything is inside this repository's folder; delete what you no longer
want. Nothing is registered with the system.

| Stage | Delete |
|---|---|
| `tree`, `build` | `coasting/main` (the build alone: `coasting/main/target`) |
| `toolchain` | `victory-data/toolchain/rustup`, `cargo`, `xwin`, `venv`, `clang`, `clang-debs`, `mingw-posix` (keep `env.sh`: it belongs to the repository) |
| `proton` | `victory-data/GE-Proton10-34-victory`, `victory-data/GE-Proton10-34`, `victory-data/src/proton-ge-custom`, `victory-data/src/wine-build`, `victory-data/src/vxall-prep-wine.sh` |
| `mesa` | `coasting/deps/mesa-src-latest`, `coasting/deps/mesa-inst-latest` |
| `dlls` | `victory-data/dlls`, `victory-data/src/vkd3d-proton` |
| `prefix` | `proton-prefix` (**your saves and settings of the game live in it**: copy them out first) |
| `game` | the link `game` (your dump itself is not touched) |
| `fsr` | `victory-data/fidelityfx-2.4.0` |
| downloads, logs | `victory-data/downloads`, `victory-data/setup-logs` |
| the game's caches | `victory-data/cache-main`, `victory-data/cache-mesa-main` |
| `packages` | `sudo apt remove` the names of the printed line, then `sudo apt autoremove` |

## Known problems

- **Moving the folder.** The installed driver's manifest names its library by
  full path. After moving or renaming this repository's folder, delete
  `coasting/deps/mesa-inst-latest` and `coasting/deps/mesa-src-latest/build`
  and run `setup/setup.sh mesa` again.
- **Processor.** Only the `znver3` build (AMD Zen 3) was ever made and run;
  the choice `coasting-build.sh` makes for other processors was checked
  against made-up flag lists, not built.
- **GE's Wine patch script reports nothing.** It has no error checking; on
  the test machine one hunk for `configure.ac` (the Le Mans Ultimate patch)
  was refused as already applied and left a `configure.ac.rej`, and the
  server still built and runs. The stage judges that step by its result; the
  full output is in `victory-data/setup-logs/ge-wine-patches.log`.
- **`victory-data/toolchain/env.sh` assumes the unpacked packages** of
  "Without sudo" (it names bison's data folder there). `setup.sh` drops that
  setting for its own builds when the folder does not exist.
- **FSR folder.** The launch script names a FidelityFX folder only when one
  is in `victory-data`. FSR is off unless you ask for it; a start with no
  such folder was not tried (see below).
- **The launcher window** needs an AppArmor profile on Ubuntu 24.04: see the
  README.

## Tested / not tested

Tested, on one machine (Ubuntu 24.04, kernel 6.17, Ryzen 9 5950X, RX 7900
XTX, GNOME on Wayland):

- `bash -n setup/setup.sh`, and `setup/setup.sh check`: every item is
  reported present there, where `./coast-main.sh` runs.
- The four patches of `setup/patches/tree`, applied by `git am` to a clean
  copy of commit `cd811c1`, give exactly the source that machine builds and
  plays (the two trees were compared file by file).
- `setup/patches/wine/wineserver-views-rbtree.patch` is the patch in the Wine
  source the running server was built from (it un-applies cleanly there).
- GE's patch script cut the way the `proton` stage cuts it is byte for byte
  the script that prepared that source.
- Every download address in the script answered when it was written
  (2026-12-01), and the checksums in the script are those of the files that
  machine uses. Not requested: Microsoft's licence address (it is the one
  xwin itself prints), the PyPI packages, and the `wine-staging` repository
  (named by GE's own `.gitmodules`).
- Each command in the stages is the command recorded from that machine's own
  setup, with the differences listed next.

Not tested:

- **The script from zero.** No stage of `setup.sh` has ever been run to make
  anything: on the one machine everything already existed, so every stage
  would skip. Expect to meet mistakes.
- **The apt route.** The package list was derived from what the builds asked
  for and found, not from an `apt install` run. A missing name is likely to
  show as a `MISSING` line or as a configure error in a log.
- **The system's clang 18 through links** (only the unpacked one was used),
  and the MinGW link folder for a "win32" default.
- **Places where the script differs from what was run:**
  - Rust is installed with `rustup toolchain install <version> --profile
    minimal --target … --component rustfmt --component clippy`; the machine
    let rustup read `rust-toolchain.toml` and ran `rustup target add`.
  - vkd3d-proton is fetched at its one commit (`git fetch --depth 1`); the
    machine cloned with `--recursive --depth 50`. The option
    `-Dc_args=-DPATHCCH_NONE=0` is given at `meson setup`; the machine set it
    afterwards with `meson configure`.
  - The tree is a plain shallow clone from GitHub; on the machine it is a
    work tree of a larger clone with the same commits.
  - Mesa's source is unpacked straight into `coasting/deps/mesa-src-latest`
    and configured with full paths; the machine used relative ones.
  - Wine's server is stripped with `strip -o`; the machine copied, then
    stripped.
  - pip is called with fixed versions and `--no-cache-dir`.
- **`ntdll.so`.** On the test machine the patched Proton copy also holds a
  rebuilt `ntdll.so` with two experimental switches. Both are off unless a
  variable is set, and `./coast-main.sh` sets neither, so this setup leaves
  GE's own `ntdll.so` in place. The starred build was not run separately
  with GE's own file.
- **The prefix made on a machine without a display**, and whether Proton
  wants anything else of Steam on another machine (it was not installed on
  the test machine either).
- **A start without a FidelityFX folder in `victory-data`**: the test
  machine has one (a community build of the DLL, not part of this setup), and
  the launch script then names it to the emulator even with FSR off.
- **FSR with AMD's SDK DLL** from the `fsr` stage on this build.
- **Any other card, processor or distribution**, and any session other than
  GNOME on Wayland.
- `shellcheck` was not available; the script was not linted.

## The patches

`setup/patches/tree/` (GPL v3, as the tree they change): the four commits
made on top of lobomfz/VIctory-xmem `cd811c1`, exported with
`git format-patch`. The author line is a neutral one and the dates are in
UTC; nothing else was changed.

1. `0001` Frame log for long sessions (`VICTORY_FRAME_LOG`).
2. `0002` Frame log: a fourth column, generated frames.
3. `0003` Crash reports show the memory near each register.
4. `0004` Records: `VICTORY_REC_BOUNDS=0` works again (reads through a record
   are then not kept inside its length; `./coast-main.sh` sets it).

`setup/patches/wine/wineserver-views-rbtree.patch`: an unchanged copy of
`linux/wineserver-views-rbtree.patch` from
`https://github.com/FiveNine/victory-proton` (commit `2910845`, 2026-11-26;
that repository carries a GPL v3 licence file). sha256
`950ff77ace62962f801f94a1c151a38faeb7396e1a6f51f2c40f90678f50e091`. Applied
with `patch -Np0` inside Wine's `server` folder.

The Mesa patch is not copied here: the `mesa` stage uses the tree's own
`coasting/main/patches/mesa.patch`.
