# Source this for a shell with the build tools that live in victory-data/toolchain
# (nothing here is installed system-wide):  . victory-data/toolchain/env.sh
#   rustup/, cargo/   Rust (the toolchain pinned by the fork's rust-toolchain.toml)
#   xwin/             MSVC runtime + Windows SDK import libraries (xwin splat)
#   sysroot/          Ubuntu packages unpacked with dpkg -x, where they are not installed: mingw-w64 gcc,
#                     widl, glslang, flex, bison (setup/SETUP.md, "Without sudo")
#   venv/             meson, ninja
_vt="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export RUSTUP_HOME="$_vt/rustup" CARGO_HOME="$_vt/cargo"
export PATH="$_vt/venv/bin:$_vt/sysroot/usr/bin:$CARGO_HOME/bin:$PATH"
# Only with the unpacked bison of sysroot/: the system's own finds its data itself.
if [ -d "$_vt/sysroot/usr/share/bison" ]; then export BISON_PKGDATADIR="$_vt/sysroot/usr/share/bison"; fi
export M4="${M4:-$(command -v m4)}"

# Cross-linking victory.exe for x86_64-pc-windows-msvc with rustc's own lld.
export VICTORY_XWIN="$_vt/xwin"
export CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER=rust-lld
export CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS="-Lnative=$VICTORY_XWIN/crt/lib/x86_64 -Lnative=$VICTORY_XWIN/sdk/lib/um/x86_64 -Lnative=$VICTORY_XWIN/sdk/lib/ucrt/x86_64"
# blake3's assembly for this target wants MASM (ml64) or clang-cl; neither is here.
command -v clang-cl >/dev/null 2>&1 || export CARGO_FEATURE_PURE=1
unset _vt
