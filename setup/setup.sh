#!/usr/bin/env bash
# Sets up everything ./coast-main.sh needs, beside the launch scripts of this
# repository, in stages. Ubuntu 24.04, an AMD Radeon card. Read setup/SETUP.md
# first: it says what each stage downloads and builds, and what was tested.
#
#   setup/setup.sh check              what is here and what is missing; changes
#                                     nothing and downloads nothing
#   setup/setup.sh all [GAME-FOLDER]  every stage below, in this order
#   setup/setup.sh <stage> [...]      one stage
#
# Stages (each one first looks whether its work is already done, and skips it):
#   packages    tools and libraries of the system; prints the "sudo apt
#               install" line for what is missing (it never runs sudo)
#   tree        the emulator's source in coasting/main: lobomfz/VIctory-xmem at
#               a fixed commit plus the patches in setup/patches/tree
#   toolchain   victory-data/toolchain: Rust, Microsoft's CRT and SDK libraries
#               (xwin; their licence is shown and asks for a typed "yes"),
#               meson and ninja, clang-cl
#   proton      victory-data/GE-Proton10-34-victory: GE-Proton10-34 with a
#               wineserver built from its own source plus one patch
#   mesa        coasting/deps/mesa-inst-latest: Mesa 26.3.1's Radeon Vulkan
#               driver with the tree's patch (the system's driver is not touched)
#   dlls        victory-data/dlls: vkd3d-proton built from source, and
#               Microsoft's d3dcompiler_47.dll
#   build       victory.exe, through ./coasting-build.sh main
#   prefix      proton-prefix/: the Wine prefix, made by Proton
#   game DIR    game -> DIR, your own dump of the title (or VICTORY_GAME
#               names the folder, for this script and the launch script alike)
#   fsr         optional, never part of "all": AMD's FidelityFX upscaler DLL
#
# Nothing here uses sudo. What the stages make stays inside this repository's
# folder (the list, and how to undo each: setup/SETUP.md).
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
SETUP="$ROOT/setup"
DATA="$ROOT/victory-data"
TC="$DATA/toolchain"
DL="$DATA/downloads"
SRC="$DATA/src"
LOGS="$DATA/setup-logs"
TREE="$ROOT/coasting/main"
DEPS="$ROOT/coasting/deps"
PROTON_STOCK="$DATA/GE-Proton10-34"
PROTON="$DATA/GE-Proton10-34-victory"
PREFIX="$ROOT/proton-prefix"
GAME_LINK="${VICTORY_GAME:-$ROOT/game}"
EXE="$TREE/target/x86_64-pc-windows-msvc/fast/victory.exe"
ICD="$DEPS/mesa-inst-latest/share/vulkan/icd.d/radeon_icd.x86_64.json"
CLANG_BIN="$TC/clang/usr/lib/llvm-18/bin"
ORIG_PATH="$PATH"

# --- What is fetched, from where, and the checksum it must have --------------
TREE_URL=https://github.com/lobomfz/VIctory-xmem.git
TREE_COMMIT=cd811c1b5ce8ddc9854230e293e9d9d2df73b44c
RUSTUP_URL=https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init
RUST_CHANNEL_DEFAULT=1.98.1          # the tree's rust-toolchain.toml decides
XWIN_VERSION=0.10.0
XWIN_NAME=xwin-$XWIN_VERSION-x86_64-unknown-linux-musl
XWIN_URL=https://github.com/Jake-Shadle/xwin/releases/download/$XWIN_VERSION/$XWIN_NAME.tar.gz
XWIN_SHA256=d870eb4b2f390878af6da1ccd3cf321d22fcb72720984853b4be732ae597fc88
MS_LICENSE_URL='https://go.microsoft.com/fwlink/?LinkId=2086102'
PIP_PACKAGES="meson==1.12.1 ninja==1.13.2 mako==1.4.3 pyyaml==6.0.4 packaging==26.4"
GE_NAME=GE-Proton10-34
GE_URL=https://github.com/GloriousEggroll/proton-ge-custom/releases/download/$GE_NAME/$GE_NAME.tar.gz
GE_SHA512=9fd0b2cfbd501c0b5c892239c392c7283a029b5e5d5a77d3f85b0ce190d555456241a18eebca16b53f094b403499201c13550a3f0b9b365e1a5eb5737cbb7303
GE_SOURCE_URL=https://github.com/GloriousEggroll/proton-ge-custom.git
GE_WINE_REVERT=e813ca5771658b00875924ab88d525322e50d39f   # named by GE's own patch script
MESA_VERSION=26.3.1
MESA_URL=https://archive.mesa3d.org/mesa-$MESA_VERSION.tar.xz
MESA_SHA256=4e4e438eac7b840a9383988cbb7c08dad8041da544b9319fc26d319fa7348961
VKD3D_URL=https://github.com/HansKristian-Work/vkd3d-proton.git
VKD3D_COMMIT=71cae091b06571e51446cf2a937f0b04c237c04d
D3DCOMPILER_URL=https://raw.githubusercontent.com/mozilla/fxc2/9aba9b11079303d5577e0e3eb455f4d00f3b5946/dll/d3dcompiler_47.dll
D3DCOMPILER_SHA256=4432bbd1a390874f3f0a503d45cc48d346abc3a8c0213c289f4b615bf0ee84f3
FSR_URL=https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_upscaler_dx12.dll
FSR_SHA256=aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace
FSR_DIR="$DATA/fidelityfx-2.4.0"

# Wine's configure for a server-only build (nothing of the desktop is linked).
WINE_CONFIGURE=(--enable-win64 --with-mingw --disable-tests --without-x --without-freetype
  --without-wayland --without-gstreamer --without-pulse --without-alsa --without-cups
  --without-sane --without-gphoto --without-v4l2 --without-usb --without-pcap --without-opencl
  --without-krb5 --without-gnutls --without-sdl --without-udev --without-dbus --without-vulkan
  --without-opengl --without-unwind --without-capi --without-netapi --without-oss
  --without-pcsclite --without-fontconfig --without-xinput --without-xinput2)

# Mesa: the Radeon Vulkan driver alone, for X11 (the options of the build the
# starred profile was measured with).
MESA_OPTIONS=(--libdir lib --buildtype release
  -Dgallium-drivers= -Dvulkan-drivers=amd -Dplatforms=x11 -Dglx=disabled -Degl=disabled
  -Dgbm=disabled -Dopengl=false -Dgles1=disabled -Dgles2=disabled -Dllvm=disabled
  -Dvulkan-layers= -Dvideo-codecs= -Dxlib-lease=disabled -Dlibunwind=disabled
  -Dvalgrind=disabled -Dzstd=enabled -Dbuild-tests=false -Dtools=
  -Dallow-fallback-for=libdrm -Dlibdrm:default_library=static)
MESA_PKGCONFIG_MODULES="x11-xcb xcb xcb-dri3 xcb-present xcb-randr xcb-shm xcb-sync xcb-xfixes xcb-keysyms xshmfence libudev libzstd zlib expat"

TOOLS="git curl tar xz patch python3 make gcc g++ strip pkg-config autoreconf flex bison glslangValidator
  x86_64-w64-mingw32-gcc x86_64-w64-mingw32-g++ x86_64-w64-mingw32-widl x86_64-w64-mingw32-windres
  x86_64-w64-mingw32-strip sha256sum sha512sum"

# --- Small helpers -----------------------------------------------------------
say() { printf '%s\n' "$*"; }
die() { printf 'setup: %s\n' "$*" >&2; exit 1; }
rel() { case "$1" in "$ROOT"/*) printf '%s' "${1#"$ROOT"/}" ;; *) printf '%s' "$1" ;; esac; }
t() { if "$@" >/dev/null 2>&1; then echo 0; else echo 1; fi; }

MISSING=0
QUIET=0
# item <0|1> <what> <path or note>: one line of the report.
item() {
  if [ "$1" = 0 ]; then
    [ "$QUIET" = 1 ] || printf '  present  %-30s %s\n' "$2" "$(rel "${3:-}")"
  else
    MISSING=$((MISSING + 1))
    [ "$QUIET" = 1 ] || printf '  MISSING  %-30s %s\n' "$2" "$(rel "${3:-}")"
  fi
}
# is <stage>: true when the stage's probe finds nothing missing.
is() {
  local m=$MISSING q=$QUIET r
  QUIET=1; MISSING=0
  "probe_$1"
  r=$MISSING; MISSING=$m; QUIET=$q
  [ "$r" = 0 ]
}
need() { local s; for s in "$@"; do is "$s" || die "stage \"$s\" is not done yet: setup/setup.sh $s"; done; }
skip() { say "$1: already done"; }

# fetch <url> <sha256> <file>: downloads beside the target, checks, then moves.
fetch() {
  local url=$1 sum=$2 to=$3
  if [ -f "$to" ] && echo "$sum  $to" | sha256sum -c --status; then return 0; fi
  mkdir -p "$(dirname "$to")"
  say "  fetching $url"
  curl -fL --retry 3 -sS -o "$to.part" "$url"
  echo "$sum  $to.part" | sha256sum -c --status || die "$url is not the file expected (sha256 differs); kept as $(rel "$to.part")"
  mv -f "$to.part" "$to"
}

# logged <name> <command...>: output to victory-data/setup-logs/<name>.log.
logged() {
  local name=$1; shift
  mkdir -p "$LOGS"
  say "  $name (log: $(rel "$LOGS/$name.log"))"
  if ! "$@" > "$LOGS/$name.log" 2>&1; then
    tail -n 25 "$LOGS/$name.log" >&2
    die "$name failed; the whole output is in $(rel "$LOGS/$name.log")"
  fi
}

# The build tools of victory-data/toolchain on PATH, as ./coasting-build.sh
# has them (victory-data/toolchain/env.sh, which comes with the repository).
MESA_PC=
load_env() {
  if [ -f "$TC/env.sh" ]; then
    set +u
    # shellcheck disable=SC1091
    . "$TC/env.sh"
    set -u
  else
    export RUSTUP_HOME="$TC/rustup" CARGO_HOME="$TC/cargo"
    export PATH="$TC/venv/bin:$TC/cargo/bin:$PATH"
  fi
  # env.sh names bison's data inside a private package folder; with the
  # system's bison there is no such folder and the variable would break it.
  if [ ! -d "${BISON_PKGDATADIR:-/nonexistent}" ]; then unset BISON_PKGDATADIR; fi
  if [ -z "${M4:-}" ]; then unset M4; fi
  # Development packages unpacked without sudo, when there are any.
  if [ -d "$TC/mesa-sysroot/usr/lib/x86_64-linux-gnu/pkgconfig" ]; then
    MESA_PC="$TC/mesa-sysroot/usr/lib/x86_64-linux-gnu/pkgconfig:$TC/mesa-sysroot/usr/share/pkgconfig"
  fi
  # MinGW with POSIX threads under the plain names (made by "packages").
  if [ -d "$TC/mingw-posix" ]; then export PATH="$TC/mingw-posix:$PATH"; fi
}
pc() { PKG_CONFIG_PATH="$MESA_PC${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}" pkg-config "$@"; }
mingw_posix() { x86_64-w64-mingw32-g++ -v 2>&1 | grep -q '^Thread model: posix'; }
rust_channel() {
  local c=
  if [ -f "$TREE/rust-toolchain.toml" ]; then
    c=$(sed -n 's/^channel *= *"\(.*\)".*/\1/p' "$TREE/rust-toolchain.toml" | head -n 1)
  fi
  printf '%s' "${c:-$RUST_CHANNEL_DEFAULT}"
}

# --- packages ----------------------------------------------------------------
probe_packages() {
  local tool path m
  for tool in $TOOLS; do
    path=$(command -v "$tool" 2>/dev/null || true)
    item "$([ -n "$path" ] && echo 0 || echo 1)" "$tool" "${path:-not on PATH}"
  done
  item "$(t python3 -c 'import venv, ensurepip')" "python3 venv module" "python3 -m venv"
  item "$(t mingw_posix)" "MinGW thread model: posix" "x86_64-w64-mingw32-g++ -v"
  for m in $MESA_PKGCONFIG_MODULES; do
    item "$(t pc --exists "$m")" "library (pkg-config) $m" "$(pc --variable=pcfiledir "$m" 2>/dev/null || echo "not found")"
  done
}
apt_line() {
  cat <<'EOF'

What is missing comes from Ubuntu's packages. This script does not run sudo;
run this yourself (as one command), then run the stage again:

  sudo apt install \
    git curl ca-certificates xz-utils patch python3 python3-venv build-essential pkg-config \
    autoconf flex bison \
    gcc-mingw-w64-x86-64-posix g++-mingw-w64-x86-64-posix mingw-w64-tools \
    glslang-tools \
    libx11-xcb-dev libxcb1-dev libxcb-dri3-dev libxcb-present-dev libxcb-randr0-dev \
    libxcb-shm0-dev libxcb-sync-dev libxcb-xfixes0-dev libxcb-keysyms1-dev libxshmfence-dev \
    libudev-dev libpciaccess-dev libdrm-dev libzstd-dev zlib1g-dev libexpat1-dev \
    clang-18 llvm-18

  line 1  downloading, unpacking, the C compiler, Python for meson
  line 2  Wine's server (configure is made again by autoconf), Mesa's parsers
  line 3  Windows cross compiler with POSIX threads, and widl: Wine's
          configure and vkd3d-proton
  line 4  the shader compiler Mesa and vkd3d-proton call while building
  lines 5-7  headers Mesa's Radeon Vulkan driver is built against
  line 8  clang-cl, for the C++ part of the emulator (mimalloc)

To undo: sudo apt remove the same names, then sudo apt autoremove.
This apt route was NOT run on the machine this setup was written on (it has
no sudo for the setup's author: the same packages were unpacked there with
"dpkg -x", see setup/SETUP.md, "Without sudo").
EOF
}
stage_packages() {
  # Ubuntu's -posix packages may leave only the -posix names: give the plain
  # names inside victory-data/toolchain (no system setting is changed).
  if ! mingw_posix 2>/dev/null && command -v x86_64-w64-mingw32-g++-posix >/dev/null 2>&1; then
    local n p
    mkdir -p "$TC/mingw-posix"
    for n in gcc g++ cpp gcc-ar gcc-nm gcc-ranlib; do
      p=$(command -v "x86_64-w64-mingw32-$n-posix" 2>/dev/null || true)
      if [ -n "$p" ]; then ln -sfn "$p" "$TC/mingw-posix/x86_64-w64-mingw32-$n"; fi
    done
    ln -sfn "$(command -v x86_64-w64-mingw32-g++-posix)" "$TC/mingw-posix/x86_64-w64-mingw32-c++"
    export PATH="$TC/mingw-posix:$PATH"
  fi
  say "packages:"
  local before=$MISSING
  probe_packages
  if [ "$MISSING" != "$before" ]; then apt_line; return 1; fi
  say "packages: all there"
}

# --- tree --------------------------------------------------------------------
probe_tree() {
  item "$(t test -f "$TREE/Cargo.toml")" "emulator source" "$TREE"
  item "$(t git -C "$TREE" merge-base --is-ancestor "$TREE_COMMIT" HEAD)" "based on ${TREE_COMMIT:0:7}" "$TREE"
  item "$(t test -f "$TREE/crates/victory-gpu/src/frame_log.rs")" "patches 0001-0002 (frame log)" "$TREE/crates/victory-gpu/src/frame_log.rs"
  item "$(t grep -q 'near each register\|fn near\|memory near' "$TREE/crates/victory-loader/src/crash.rs")" "patch 0003 (crash reports)" "$TREE/crates/victory-loader/src/crash.rs"
  item "$(t grep -q VICTORY_REC_BOUNDS "$TREE/crates/victory-shader/src/emit/mod.rs")" "patch 0004 (VICTORY_REC_BOUNDS)" "$TREE/crates/victory-shader/src/emit/mod.rs"
  item "$(t test -f "$TREE/patches/mesa.patch")" "the tree's Mesa patch" "$TREE/patches/mesa.patch"
}
stage_tree() {
  if is tree; then skip tree; return 0; fi
  say "tree: $TREE_URL at ${TREE_COMMIT:0:7}, plus setup/patches/tree"
  if [ ! -e "$TREE" ]; then
    mkdir -p "$TREE"
    git init -q "$TREE"
    git -C "$TREE" remote add origin "$TREE_URL"
    git -C "$TREE" fetch -q --depth 1 origin "$TREE_COMMIT"
    git -C "$TREE" checkout -q -b vxall-main FETCH_HEAD
  fi
  [ -f "$TREE/Cargo.toml" ] || die "$(rel "$TREE") exists but is not the emulator's source; move it away and run this stage again"
  [ "$(git -C "$TREE" rev-parse HEAD)" = "$TREE_COMMIT" ] ||
    die "$(rel "$TREE") is not at $TREE_COMMIT and lacks the patches; this stage only patches that commit"
  [ -z "$(git -C "$TREE" status --porcelain)" ] || die "$(rel "$TREE") has changes of its own; not patching over them"
  # A neutral identity for these commits: the person's own git identity is not used.
  git -C "$TREE" -c user.name='VXALL setup' -c user.email='vxall@localhost' \
    am -q --committer-date-is-author-date "$SETUP"/patches/tree/*.patch
  is tree || die "the patches applied but the tree does not look as expected"
  say "tree: done ($(git -C "$TREE" log -1 --format='%h %s' | cut -c1-70))"
}

# --- toolchain ---------------------------------------------------------------
probe_toolchain() {
  local ch; ch=$(rust_channel)
  item "$(t test -f "$TC/env.sh")" "build environment file" "$TC/env.sh"
  item "$(t test -x "$TC/cargo/bin/rustup")" "rustup" "$TC/cargo/bin/rustup"
  item "$(t test -x "$TC/cargo/bin/cargo")" "cargo" "$TC/cargo/bin/cargo"
  item "$(t test -d "$TC/rustup/toolchains/$ch-x86_64-unknown-linux-gnu/lib/rustlib/x86_64-pc-windows-msvc")" \
    "Rust $ch, Windows target" "$TC/rustup/toolchains/$ch-x86_64-unknown-linux-gnu"
  item "$(t test -d "$TC/xwin/crt/lib/x86_64" -a -d "$TC/xwin/sdk/lib/um/x86_64" -a -d "$TC/xwin/sdk/lib/ucrt/x86_64")" \
    "Microsoft CRT and SDK libraries" "$TC/xwin"
  item "$(t test -d "$TC/xwin/crt/include" -a -d "$TC/xwin/sdk/include/ucrt")" "Microsoft CRT and SDK headers" "$TC/xwin"
  item "$(t test -x "$TC/venv/bin/meson" -a -x "$TC/venv/bin/ninja")" "meson and ninja" "$TC/venv/bin"
  item "$(t "$TC/venv/bin/python3" -c 'import mako, yaml, packaging')" "Python modules for Mesa" "$TC/venv"
  item "$(t test -x "$CLANG_BIN/clang-cl" -a -x "$CLANG_BIN/llvm-lib")" "clang-cl and llvm-lib" "$CLANG_BIN"
}
accept_microsoft_license() {
  cat <<EOF

The next step downloads Microsoft's C runtime and Windows SDK headers and
libraries from Microsoft's own servers, with the tool "xwin". They are
Microsoft's, under Microsoft's licence terms:

  $MS_LICENSE_URL

Read them. They are yours to accept or not; nothing is downloaded otherwise.
EOF
  [ -t 0 ] || die "this question needs a terminal: run setup/setup.sh toolchain yourself"
  local answer
  read -r -p 'Do you accept the licence at that address? Type "yes" to go on: ' answer
  [ "$answer" = yes ] || die "not accepted: nothing was downloaded. The emulator cannot be built without these libraries."
}
toolchain_rust() {
  local ch; ch=$(rust_channel)
  if [ ! -x "$TC/cargo/bin/rustup" ]; then
    say "  rustup, into $(rel "$TC") (nothing in your home folder or shell profile)"
    mkdir -p "$DL"
    curl -fL --retry 3 -sS -o "$DL/rustup-init.part" "$RUSTUP_URL"
    # The checksum comes from the same server: it guards against a broken
    # download, not against the server itself.
    local sum; sum=$(curl -fL --retry 3 -sS "$RUSTUP_URL.sha256" | cut -d' ' -f1)
    echo "$sum  $DL/rustup-init.part" | sha256sum -c --status || die "rustup-init: checksum differs"
    mv -f "$DL/rustup-init.part" "$DL/rustup-init"
    chmod +x "$DL/rustup-init"
    logged rustup-init "$DL/rustup-init" -y --no-modify-path --profile minimal --default-toolchain none
  fi
  if [ ! -d "$TC/rustup/toolchains/$ch-x86_64-unknown-linux-gnu/lib/rustlib/x86_64-pc-windows-msvc" ]; then
    logged rust-toolchain "$TC/cargo/bin/rustup" toolchain install "$ch" --profile minimal \
      --target x86_64-pc-windows-msvc --component rustfmt --component clippy
  fi
}
toolchain_xwin() {
  if [ -d "$TC/xwin/crt/lib/x86_64" ] && [ -d "$TC/xwin/sdk/lib/um/x86_64" ] && [ -d "$TC/xwin/sdk/lib/ucrt/x86_64" ]; then return 0; fi
  accept_microsoft_license
  fetch "$XWIN_URL" "$XWIN_SHA256" "$DL/$XWIN_NAME.tar.gz"
  mkdir -p "$DL/xwin-bin"
  tar -xzf "$DL/$XWIN_NAME.tar.gz" -C "$DL/xwin-bin"
  logged xwin "$DL/xwin-bin/$XWIN_NAME/xwin" --accept-license --arch x86_64 \
    --cache-dir "$DL/xwin-cache" splat --output "$TC/xwin"
}
toolchain_venv() {
  if [ ! -x "$TC/venv/bin/pip" ]; then PATH="$ORIG_PATH" python3 -m venv "$TC/venv"; fi
  if ! "$TC/venv/bin/python3" -c 'import mako, yaml, packaging' 2>/dev/null ||
     [ ! -x "$TC/venv/bin/meson" ] || [ ! -x "$TC/venv/bin/ninja" ]; then
    # shellcheck disable=SC2086
    logged pip "$TC/venv/bin/pip" install --no-cache-dir $PIP_PACKAGES
  fi
}
toolchain_clang() {
  if [ -x "$CLANG_BIN/clang-cl" ] && [ -x "$CLANG_BIN/llvm-lib" ]; then return 0; fi
  if [ -x /usr/lib/llvm-18/bin/clang ] && [ -x /usr/lib/llvm-18/bin/llvm-ar ]; then
    # The system's clang 18 under the two names ./coasting-build.sh looks for.
    mkdir -p "$CLANG_BIN"
    ln -sfn /usr/lib/llvm-18/bin/clang "$CLANG_BIN/clang-cl"
    ln -sfn /usr/lib/llvm-18/bin/llvm-ar "$CLANG_BIN/llvm-lib"
  else
    # Without it: Ubuntu's packages unpacked here, not installed (no sudo).
    command -v apt-get >/dev/null && command -v dpkg >/dev/null ||
      die "no clang 18: sudo apt install clang-18 llvm-18, then run this stage again"
    mkdir -p "$TC/clang-debs" "$TC/clang"
    (cd "$TC/clang-debs" && logged clang-download apt-get download clang-18 libclang-common-18-dev llvm-18)
    local d
    for d in "$TC"/clang-debs/*.deb; do dpkg -x "$d" "$TC/clang"; done
    [ -e "$CLANG_BIN/clang-cl" ] || ln -s clang "$CLANG_BIN/clang-cl"
  fi
  "$CLANG_BIN/clang-cl" --version >/dev/null 2>&1 ||
    die "clang-cl does not start (it needs the system's libclang-cpp18 and libllvm18): sudo apt install clang-18 llvm-18"
}
stage_toolchain() {
  if is toolchain; then skip toolchain; return 0; fi
  [ -f "$TC/env.sh" ] || die "$(rel "$TC/env.sh") is missing: it is a file of this repository"
  need packages
  say "toolchain: into $(rel "$TC")"
  toolchain_rust
  toolchain_xwin
  toolchain_venv
  toolchain_clang
  is toolchain || die "toolchain: something is still missing; setup/setup.sh check says what"
  say "toolchain: done"
}

# --- proton ------------------------------------------------------------------
wine_is_wrapper() { head -c 2 "$PROTON/files/bin/wine" 2>/dev/null | grep -q '#!' && grep -q wine64 "$PROTON/files/bin/wine"; }
wineserver_is_ours() {
  local ours="$PROTON/files/bin/wineserver" stock="$PROTON_STOCK/files/bin/wineserver"
  [ -x "$ours" ] || return 1
  [ -f "$stock" ] || return 0
  ! [ "$ours" -ef "$stock" ] && ! cmp -s "$ours" "$stock"
}
probe_proton() {
  item "$(t test -f "$PROTON/proton" -a -x "$PROTON/files/bin/wine64")" "GE-Proton10-34, our copy" "$PROTON"
  item "$(t wineserver_is_ours)" "wineserver with the view tree" "$PROTON/files/bin/wineserver"
  item "$(t wine_is_wrapper)" "wine -> wine64 wrapper" "$PROTON/files/bin/wine"
}
proton_copy() {
  if [ ! -f "$PROTON_STOCK/proton" ]; then
    mkdir -p "$DL"
    if ! echo "$GE_SHA512  $DL/$GE_NAME.tar.gz" | sha512sum -c --status 2>/dev/null; then
      say "  fetching $GE_URL (about 500 MB)"
      curl -fL --retry 3 -sS -o "$DL/$GE_NAME.tar.gz.part" "$GE_URL"
      echo "$GE_SHA512  $DL/$GE_NAME.tar.gz.part" | sha512sum -c --status || die "$GE_NAME.tar.gz is not the file expected (sha512 differs)"
      mv -f "$DL/$GE_NAME.tar.gz.part" "$DL/$GE_NAME.tar.gz"
    fi
    tar -xzf "$DL/$GE_NAME.tar.gz" -C "$DATA"
  fi
  # A copy made of hard links: it costs no room. Every file changed below is
  # written as a NEW file and moved into place, never through a link, so the
  # untouched GE-Proton10-34 beside it stays as released.
  if [ ! -d "$PROTON" ]; then cp -al "$PROTON_STOCK" "$PROTON"; fi
}
proton_wineserver() {
  if wineserver_is_ours; then return 0; fi
  local ge="$SRC/proton-ge-custom" b="$SRC/wine-build" bin="$PROTON/files/bin"
  mkdir -p "$SRC"
  if [ ! -d "$ge/.git" ]; then
    logged ge-source git clone --quiet --depth 1 --branch "$GE_NAME" "$GE_SOURCE_URL" "$ge"
  fi
  if ! grep -q views_tree "$ge/wine/server/process.h" 2>/dev/null; then
    logged ge-wine-source git -C "$ge" -c protocol.version=2 submodule update --init --depth 1 wine wine-staging
    git -C "$ge/wine" fetch --quiet --depth 2 origin "$GE_WINE_REVERT"
    # GE's own patch script, the part that prepares Wine (the rest of it
    # prepares libraries the server does not use).
    { sed -n 1,15p "$ge/patches/protonprep-valve-staging.sh"
      sed -n '/^### (2) WINE PATCHING ###/,$p' "$ge/patches/protonprep-valve-staging.sh"; } > "$SRC/vxall-prep-wine.sh"
    mkdir -p "$LOGS"
    say "  GE's Wine patches (log: $(rel "$LOGS/ge-wine-patches.log"))"
    # That script checks nothing itself (one hunk of configure.ac is refused
    # as already there, as on the machine this was written on): judged by
    # what it leaves.
    (cd "$ge" && bash "$SRC/vxall-prep-wine.sh" > "$LOGS/ge-wine-patches.log" 2>&1) || true
    [ -x "$ge/wine/configure" ] && [ -f "$ge/wine/server/protocol.def" ] ||
      die "GE's Wine source did not come out prepared; see $(rel "$LOGS/ge-wine-patches.log")"
    (cd "$ge/wine/server" && patch -Np0 --dry-run < "$SETUP/patches/wine/wineserver-views-rbtree.patch" > /dev/null) ||
      die "setup/patches/wine/wineserver-views-rbtree.patch does not apply to $(rel "$ge/wine/server")"
    (cd "$ge/wine/server" && patch -Np0 < "$SETUP/patches/wine/wineserver-views-rbtree.patch" > /dev/null)
  fi
  mkdir -p "$b"
  if [ ! -f "$b/Makefile" ]; then
    (cd "$b" && logged wine-configure "$ge/wine/configure" "${WINE_CONFIGURE[@]}")
  fi
  (cd "$b" && logged wineserver-build make -j"$(nproc)" server/wineserver)
  strip -o "$bin/wineserver.new" "$b/server/wineserver"
  mv -f "$bin/wineserver.new" "$bin/wineserver"
}
proton_wine_wrapper() {
  if wine_is_wrapper; then return 0; fi
  local bin="$PROTON/files/bin"
  # The 32-bit loader keeps its file under another name (a rename: the link
  # in the untouched GE-Proton10-34 is not affected).
  if [ -e "$bin/wine" ] && [ ! -e "$bin/wine.i386" ]; then mv "$bin/wine" "$bin/wine.i386"; fi
  cat > "$bin/wine.new" <<'EOF'
#!/bin/sh
# victory.exe is 64-bit. The 32-bit loader this name normally is (kept beside
# this file as wine.i386) needs a 32-bit C library, which a 64-bit Ubuntu does
# not have unless it was added: hand everything to the 64-bit loader.
exec "$(dirname "$(readlink -f "$0")")/wine64" "$@"
EOF
  chmod +x "$bin/wine.new"
  mv -f "$bin/wine.new" "$bin/wine"
}
stage_proton() {
  if is proton; then skip proton; return 0; fi
  need packages
  say "proton: $(rel "$PROTON")"
  proton_copy
  proton_wineserver
  proton_wine_wrapper
  is proton || die "proton: something is still missing; setup/setup.sh check says what"
  say "proton: done"
}

# --- mesa --------------------------------------------------------------------
icd_library() { sed -n 's/.*"library_path": *"\(.*\)".*/\1/p' "$ICD" 2>/dev/null | head -n 1; }
probe_mesa() {
  local lib; lib=$(icd_library)
  item "$(t test -f "$ICD")" "Radeon Vulkan driver, manifest" "$ICD"
  item "$(t test -n "$lib" -a -f "$lib")" "Radeon Vulkan driver, library" "${lib:-$DEPS/mesa-inst-latest/lib/libvulkan_radeon.so}"
}
stage_mesa() {
  if is mesa; then skip mesa; return 0; fi
  need packages tree toolchain
  local src="$DEPS/mesa-src-latest" patch="$TREE/patches/mesa.patch"
  say "mesa: Mesa $MESA_VERSION with $(rel "$patch") -> $(rel "$DEPS/mesa-inst-latest")"
  if [ ! -d "$src" ]; then
    fetch "$MESA_URL" "$MESA_SHA256" "$DL/mesa-src/mesa-$MESA_VERSION.tar.xz"
    mkdir -p "$src.part"
    tar -xJf "$DL/mesa-src/mesa-$MESA_VERSION.tar.xz" -C "$src.part" --strip-components=1
    (cd "$src.part" && patch -p1 -s < "$patch") || die "the tree's Mesa patch does not apply to Mesa $MESA_VERSION"
    mv "$src.part" "$src"
  elif ! (cd "$src" && patch -R -p1 -s --dry-run < "$patch" > /dev/null 2>&1); then
    die "$(rel "$src") is there but does not carry the tree's Mesa patch; move it away and run this stage again"
  fi
  # The installed driver's manifest names its library by full path: after
  # moving this repository's folder, delete coasting/deps/mesa-inst-latest
  # and coasting/deps/mesa-src-latest/build and run this stage again.
  rm -rf "$src/build"
  local args=("$src/build" "$src" --prefix "$DEPS/mesa-inst-latest" "${MESA_OPTIONS[@]}")
  if [ -n "$MESA_PC" ]; then args+=(--pkg-config-path "$MESA_PC"); fi
  logged mesa-configure meson setup "${args[@]}"
  logged mesa-build ninja -C "$src/build" install
  is mesa || die "mesa: built, but the driver is not where it should be"
  say "mesa: done"
}

# --- dlls --------------------------------------------------------------------
probe_dlls() {
  item "$(t test -f "$DATA/dlls/vkd3d-master/d3d12.dll")" "vkd3d-proton d3d12.dll" "$DATA/dlls/vkd3d-master/d3d12.dll"
  item "$(t test -f "$DATA/dlls/vkd3d-master/d3d12core.dll")" "vkd3d-proton d3d12core.dll" "$DATA/dlls/vkd3d-master/d3d12core.dll"
  item "$(t test -f "$DATA/dlls/d3dcompiler_47.dll")" "Microsoft d3dcompiler_47.dll" "$DATA/dlls/d3dcompiler_47.dll"
}
stage_dlls() {
  if is dlls; then skip dlls; return 0; fi
  need packages toolchain
  say "dlls: $(rel "$DATA/dlls")"
  local v="$SRC/vkd3d-proton" out="$DATA/dlls/vkd3d-master"
  if [ ! -f "$out/d3d12.dll" ] || [ ! -f "$out/d3d12core.dll" ]; then
    if [ ! -d "$v/.git" ]; then
      mkdir -p "$v"
      git init -q "$v"
      git -C "$v" remote add origin "$VKD3D_URL"
    fi
    if [ "$(git -C "$v" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$VKD3D_COMMIT" ]; then
      logged vkd3d-source git -C "$v" fetch -q --depth 1 origin "$VKD3D_COMMIT"
      git -C "$v" checkout -q --detach FETCH_HEAD
    fi
    logged vkd3d-submodules git -C "$v" submodule update -q --init --recursive --depth 1
    if [ ! -f "$v/build.64/build.ninja" ]; then
      # PATHCCH_NONE: Ubuntu 24.04's MinGW headers (version 11) do not name it.
      (cd "$v" && logged vkd3d-configure meson setup --cross-file build-win64.txt --buildtype release --strip \
        -Denable_tests=false -Denable_extras=false -Dc_args=-DPATHCCH_NONE=0 build.64)
    fi
    logged vkd3d-build ninja -C "$v/build.64"
    mkdir -p "$out"
    cp "$v/build.64/libs/d3d12core/d3d12core.dll" "$v/build.64/libs/d3d12/d3d12.dll" "$out/"
    git -C "$v" rev-parse HEAD > "$out/COMMIT"
  fi
  # Microsoft's HLSL compiler (Windows 10 SDK build), from the address the
  # tree's own setup.sh takes it from. Wine's own cannot build the emulator's
  # helper shaders.
  fetch "$D3DCOMPILER_URL" "$D3DCOMPILER_SHA256" "$DATA/dlls/d3dcompiler_47.dll"
  is dlls || die "dlls: something is still missing"
  say "dlls: done"
}

# --- build -------------------------------------------------------------------
probe_build() { item "$(t test -f "$EXE")" "victory.exe" "$EXE"; }
stage_build() {
  if is build; then skip build; return 0; fi
  need tree toolchain
  [ -x "$ROOT/coasting-build.sh" ] || die "no coasting-build.sh beside setup/: it is a file of this repository"
  say "build: ./coasting-build.sh main (a few minutes; log: coasting/cargo-build-main.log)"
  "$ROOT/coasting-build.sh" main
  is build || die "build: no $(rel "$EXE")"
  say "build: done"
}

# --- prefix ------------------------------------------------------------------
probe_prefix() { item "$(t test -f "$PREFIX/pfx/system.reg")" "Wine prefix" "$PREFIX/pfx"; }
stage_prefix() {
  if is prefix; then skip prefix; return 0; fi
  need proton
  say "prefix: Proton makes $(rel "$PREFIX") (it starts Wine once, without the game)"
  mkdir -p "$PREFIX" "$LOGS"
  # Proton's own first run: it also puts its dxgi.dll into the prefix, which
  # the launch script asks for. Steam itself is not needed; Proton only wants
  # the variable to be set.
  PATH="$ORIG_PATH" STEAM_COMPAT_DATA_PATH="$PREFIX" \
    STEAM_COMPAT_CLIENT_INSTALL_PATH="${STEAM_COMPAT_CLIENT_INSTALL_PATH:-$HOME/.local/share/Steam}" \
    "$PROTON/proton" run cmd /c exit > "$LOGS/prefix.log" 2>&1 || true
  is prefix || { tail -n 25 "$LOGS/prefix.log" >&2; die "prefix: Proton did not make it; see $(rel "$LOGS/prefix.log")"; }
  say "prefix: done"
}

# --- game --------------------------------------------------------------------
probe_game() {
  item "$(t test -f "$GAME_LINK/shaders.rpf")" "your dump: shaders.rpf" "$GAME_LINK/shaders.rpf"
  item "$(t test -f "$GAME_LINK/game_scarlett_master.exe")" "your dump: the title's program" "$GAME_LINK/game_scarlett_master.exe"
}
stage_game() {
  if is game; then skip game; return 0; fi
  local dir=${1:-}
  [ -n "$dir" ] || die "game: give the folder of your own dump of the title: setup/setup.sh game /path/to/folder
       (the folder that holds shaders.rpf and game_scarlett_master.exe; this setup does not provide it)"
  dir=$(readlink -f "$dir")
  [ -f "$dir/shaders.rpf" ] && [ -f "$dir/game_scarlett_master.exe" ] ||
    die "game: $dir does not hold shaders.rpf and game_scarlett_master.exe"
  if [ -e "$GAME_LINK" ] || [ -L "$GAME_LINK" ]; then
    die "game: $(rel "$GAME_LINK") is already there and is not such a folder; look at it and remove it yourself"
  fi
  ln -s "$dir" "$GAME_LINK"
  say "game: $(rel "$GAME_LINK") -> $dir"
}

# --- fsr (optional) ----------------------------------------------------------
probe_fsr() { item "$(t test -f "$FSR_DIR/amd_fidelityfx_upscaler_dx12.dll")" "AMD FidelityFX upscaler DLL" "$FSR_DIR/amd_fidelityfx_upscaler_dx12.dll"; }
stage_fsr() {
  if is fsr; then skip fsr; else
    say "fsr: AMD's FidelityFX SDK 2.4.0 upscaler DLL, from AMD's own repository"
    fetch "$FSR_URL" "$FSR_SHA256" "$FSR_DIR/amd_fidelityfx_upscaler_dx12.dll"
  fi
  local win="Z:${FSR_DIR//\//\\}"
  cat <<EOF
fsr: the launch script takes this folder when it is the only FidelityFX one
in victory-data; to name it yourself:
  VICTORY_FIDELITYFX_DIR='$win' VICTORY_FSR_4K=quality ./coast-main.sh
Not tested with this file on the machine this setup was written on, and FSR 4
on Radeon may also want the driver's own model file, which this stage does
not fetch (setup/SETUP.md, "FSR").
EOF
}

# --- check, all --------------------------------------------------------------
STAGES="packages tree toolchain proton mesa dlls build prefix game"
do_check() {
  local s total=0 before
  say "root: . (the folder that holds setup/)"
  for s in $STAGES; do
    before=$MISSING
    say "$s:"
    "probe_$s"
    if [ "$MISSING" != "$before" ]; then total=$((total + MISSING - before)); fi
  done
  local m=$MISSING
  say "fsr (optional, not counted):"
  probe_fsr
  MISSING=$m
  if [ "$total" = 0 ]; then
    say "check: everything ./coast-main.sh needs is present"
  else
    say "check: $total missing; run the stage named above each MISSING line (setup/setup.sh <stage>)"
    return 1
  fi
}
do_all() {
  local game_dir=${1:-}
  stage_packages
  stage_tree
  stage_toolchain
  stage_proton
  stage_mesa
  stage_dlls
  stage_build
  stage_prefix
  if is game || [ -n "$game_dir" ]; then stage_game "$game_dir"; else
    say "game: not set yet: setup/setup.sh game /path/to/your/dump"
    return 0
  fi
  cat <<'EOF'

All stages are done. Before the first play, once each (no window opens):
  ./coast-main.sh shaders     translates the title's shaders (minutes)
  ./coast-main.sh prepare     builds every pipeline (several minutes, several GB)
Then:
  ./coast-main.sh
EOF
}
usage() { sed -n '2,32p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

load_env
cmd=${1:-}
case "$cmd" in
  check) do_check ;;
  all) shift; do_all "$@" ;;
  packages|tree|toolchain|proton|mesa|dlls|build|prefix|fsr) "stage_$cmd" ;;
  game) shift; stage_game "$@" ;;
  ""|-h|--help|help) usage ;;
  *) usage >&2; exit 2 ;;
esac
