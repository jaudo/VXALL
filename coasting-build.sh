#!/usr/bin/env bash
# Builds victory.exe in one of the coasting trees (coasting/<tree>: fg, repo,
# upstream, latest, main) the way the launchers expect it: our toolchain
# (victory-data/toolchain), profile "fast" (release), diagnostics, for this
# processor's family: znver3 on AMD Zen 3 and later, x86-64-v3 on another
# one with AVX2, the compiler's default otherwise (COASTING_CPU names another).
#   ./coasting-build.sh fg          about 2.5 minutes from clean
#   ./coasting-build.sh latest
# The exe: coasting/<tree>/target/x86_64-pc-windows-msvc/fast/victory.exe;
# the one before is kept beside it as victory.exe.previous. Log:
# coasting/cargo-build-<tree>.log.
#
# lobomfz/VIctory-xmem from 9f573f8 on (coasting/latest) links mimalloc, C++
# built for the MSVC target: clang 18 from Ubuntu's packages, unpacked (no
# install) into victory-data/toolchain/clang:
#   cd victory-data/toolchain/clang-debs && apt download clang-18 libclang-common-18-dev llvm-18
#   for d in *.deb; do dpkg -x "$d" ../clang; done
#   ln -s clang ../clang/usr/lib/llvm-18/bin/clang-cl
# with the headers of toolchain/xwin. Their C++ library asks for clang 19;
# _ALLOW_COMPILER_AND_STL_VERSION_MISMATCH lets 18 through (mimalloc only
# takes <atomic> from it). The compiler is named to cargo for the build only,
# not put on PATH: the other trees build as before (blake3 without assembly).
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
TREE="${1:?usage: coasting-build.sh <tree>}"
DIR="$HERE/coasting/$TREE"
[ -f "$DIR/Cargo.toml" ] || { echo "no tree $DIR" >&2; exit 1; }
if pgrep -f 'victory\.exe (run|shaders|warm)' >/dev/null; then echo "the game is running: not building beside it" >&2; exit 1; fi
T="$HERE/victory-data/toolchain"
. "$T/env.sh"
B="$T/clang/usr/lib/llvm-18/bin"
if [ -x "$B/clang-cl" ]; then
  X="$T/xwin"
  export CC_x86_64_pc_windows_msvc="$B/clang-cl" CXX_x86_64_pc_windows_msvc="$B/clang-cl"
  export AR_x86_64_pc_windows_msvc="$B/llvm-lib"
  export CFLAGS_x86_64_pc_windows_msvc="/imsvc $X/crt/include /imsvc $X/sdk/include/ucrt /imsvc $X/sdk/include/um /imsvc $X/sdk/include/shared"
  export CXXFLAGS_x86_64_pc_windows_msvc="$CFLAGS_x86_64_pc_windows_msvc -D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH"
fi
CPU="${COASTING_CPU:-}"
if [ -z "$CPU" ]; then
  FLAGS=" $(/usr/bin/grep -m1 '^flags' /proc/cpuinfo) "
  CPU=znver3
  for f in vaes vpclmulqdq pku sse4a clzero avx2; do
    case "$FLAGS" in *" $f "*) ;; *) CPU= ;; esac
  done
  if [ -z "$CPU" ]; then case "$FLAGS" in *" avx2 "*" bmi2 "*|*" bmi2 "*" avx2 "*) CPU=x86-64-v3 ;; esac; fi
fi
[ -z "$CPU" ] || export CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS="$CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS -C target-cpu=$CPU"
echo "target-cpu: ${CPU:-default}"
EXE="$DIR/target/x86_64-pc-windows-msvc/fast/victory.exe"
[ -f "$EXE" ] && cp -p "$EXE" "$EXE.previous"
cd "$DIR"
status=0
nice -n 5 cargo build --locked --target x86_64-pc-windows-msvc --config 'profile.fast.inherits="release"' \
  --profile fast -p victory --features diagnostics --bins > "$HERE/coasting/cargo-build-$TREE.log" 2>&1 || status=$?
tail -n 3 "$HERE/coasting/cargo-build-$TREE.log"
[ "$status" = 0 ] && ls -l "$EXE"
exit "$status"
