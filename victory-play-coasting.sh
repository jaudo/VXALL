#!/usr/bin/env bash
# Plays coasting (codeberg.org/erry/coasting, "coastingVI | xmem", a fork of
# lobomfz/VIctory-xmem), cloned to coasting/repo and built there with our
# toolchain (fast profile, znver3, diagnostics). Its idea: a patched RADV
# (coasting/repo/patches/mesa.patch, built into coasting/deps/mesa-inst, used
# only by this process tree) puts the title's graphics memory at the title's
# own addresses for both the CPU and the card, so the card reads it in place:
# no copies, write watch or protection guards. Needs resizable BAR (on here).
# Frame generation is not in coasting itself: the default build here is our
# port of AMD's (coasting/fg, branch fg-coasting); COASTING_TREE=repo runs
# coasting as cloned (no frame generation).
#
#   ./victory-play-coasting.sh               play (Series S, 1920x1080)
#       Each play is a session: victory-data/sessions/<date>-<profile>/ keeps its
#       frame log (a line per frame), log and settings, and at exit the frame
#       rate is printed (in the world: 1%/10% low, avg, median, top 10%; and on
#       screen with frame generation) and added to sessions.tsv
#       (./victory-session.sh --all lists them). VICTORY_SESSION=0: none.
#       The profiles: ./coast-fg.sh, ./coast-fsr4.sh, ./coast-upstream.sh, ./coast-latest.sh,
#       ./coast-main.sh.
#   ./victory-play-coasting.sh --background  hands-off run (victory-bench.sh)
#   ./victory-play-coasting.sh shaders       translate all the title's shaders ahead (no window)
#   ./victory-play-coasting.sh warm          make the pipelines seen in play ahead (no window)
#   ./victory-play-coasting.sh prepare       make every pipeline ahead (no window, several minutes)
#   VICTORY_CONSOLE=series-x ./victory-play-coasting.sh    the console the author measured
#   VICTORY_UNIFIED=0 ./victory-play-coasting.sh           copies as before (no unified memory)
#   VICTORY_RECORDS=0 ./victory-play-coasting.sh           without coasting's records path (~6 fps less)
#   VICTORY_RECORDS_CARD=1 ./victory-play-coasting.sh      records table in video memory (black 3D picture here)
#   VICTORY_FSR=balanced ./victory-play-coasting.sh        FSR 4.1.2 preset (quality by default, Series S)
#   VICTORY_FSR=0 ./victory-play-coasting.sh               the game's own upscaler
#   VICTORY_FRAMEGEN=0 ./victory-play-coasting.sh          no generated frames (AMD FSR 3.1.6 frame
#       generation from victory-data/fidelityfx-2.4.0, Series S, on by default)
#   COASTING_TREE=repo ./victory-play-coasting.sh          coasting as cloned, no frame generation
#   COASTING_MESA=<dir in coasting/deps>                   another build of the patched driver (mesa-inst)
#   COASTING_VKD3D=<dir in victory-data/dlls>              another build of vkd3d-proton (vkd3d-master), for a
#       tree whose patches change it too; the DLLs beside the tree's exe are replaced when they differ
#   COASTING_SETTINGS=upstream                             for a tree whose fast paths are no longer
#       switches (lobomfz/VIctory-xmem 109cdb5, ./coast-latest.sh): none of run.sh's
#       settings below, only the log, output size, panel and input ones, and its
#       run.sh's RADV_PERFTEST=nosam (NOSAM=0: without it)
#   VICTORY_NATIVE_INPUT=1 ./victory-play-coasting.sh      coasting's keyboard+mouse mode (grabs the
#       mouse for mouse-look; F2/F6/` frees it). Off here: the mouse stays free to resize the window.
#
# The settings are those of coasting's run.sh "play" (each one overridable from
# the environment), with this machine's: our GE-Proton10-34-victory (its
# wineserver has the same view-tree change as coasting's patches/wine.patch),
# vkd3d-proton victory-data/dlls/vkd3d-master (the commit coasting pins),
# proton-prefix/ and the saves in victory-data/data like the other launchers,
# its own shader caches. Not taken from run.sh: its systemd-run memory cap and
# unshare (no network) wrapper, and the sudo lines (GPU power control).
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DATA="$HERE/victory-data"
TREE="${COASTING_TREE:-fg}"
EXE="$HERE/coasting/$TREE/target/x86_64-pc-windows-msvc/${COASTING_BUILD:-fast}/victory.exe"
# The title: VICTORY_GAME, or the folder (or link) "game" beside this file.
GAME="${VICTORY_GAME:-$HERE/game}"
PROTON="$DATA/GE-Proton10-34-victory"
ICD="$HERE/coasting/deps/${COASTING_MESA:-mesa-inst}/share/vulkan/icd.d/radeon_icd.x86_64.json"
VKD3D="$DATA/dlls/${COASTING_VKD3D:-vkd3d-master}"
SETTINGS="${COASTING_SETTINGS:-coasting}"
fail() { echo "victory-play-coasting: $*" >&2; exit 1; }
[ -f "$EXE" ] || fail "no $EXE (build coasting/$TREE first)"
[ -f "$GAME/game_scarlett_master.exe" ] || fail "no title in $GAME (your own dump: a folder or link named \"game\" beside this file, or VICTORY_GAME)"
[ -f "$ICD" ] || fail "no patched Mesa at $ICD"
[ -x "$PROTON/files/bin/wine" ] || fail "no $PROTON"
[ -f "$VKD3D/d3d12core.dll" ] || fail "no vkd3d-proton in $VKD3D"
winpath() { echo "Z:${1//\//\\}"; }
def() { local k="${1%%=*}"; [ -n "${!k+x}" ] || export "$1"; }

# The patched driver, for this process tree only (the desktop keeps the system's).
export VK_DRIVER_FILES="$ICD" VK_ICD_FILENAMES="$ICD"
def MESA_SHADER_CACHE_DIR="$DATA/cache-mesa-coasting"
def MESA_SHADER_CACHE_MAX_SIZE=16G
mkdir -p "$MESA_SHADER_CACHE_DIR"
# coasting's env.sh
def GLIBC_TUNABLES=glibc.pthread.rseq=0
def RADV_LAZY_L2_WRITEBACK=1

export STEAM_COMPAT_CLIENT_INSTALL_PATH="$HOME/.local/share/Steam"
export STEAM_COMPAT_DATA_PATH="$HERE/proton-prefix"
export WINEPREFIX="$STEAM_COMPAT_DATA_PATH/pfx"
[ -d "$WINEPREFIX" ] || fail "no prefix $WINEPREFIX (setup/setup.sh prefix makes it)"
CACHE="${VICTORY_CACHE_PATH:-$DATA/cache-coasting}"
mkdir -p "$CACHE" "$DATA/data"
export VICTORY_GAME_DIR="$(winpath "$GAME")" VICTORY_CACHE_DIR="$(winpath "$CACHE")"
export VICTORY_DATA_DIR="$(winpath "$DATA/data")"
# The DLLs beside the exe, found before the prefix's own.
dir="$(dirname "$EXE")"
for f in "$VKD3D/d3d12.dll" "$VKD3D/d3d12core.dll" "$DATA/dlls/d3dcompiler_47.dll"; do
  cmp -s "$f" "$dir/${f##*/}" || cp "$f" "$dir/"
done
export WINEDLLOVERRIDES="mmdevapi=b;d3d12,d3d12core,dxgi=n,b;d3dcompiler_47=n,b;winemenubuilder.exe=d"
export WINEFSYNC=1 WINEDEBUG="${WINEDEBUG:--all}"

# coasting's run.sh, all modes (its unset of the frame generation settings
# only where the build has none)
export DISABLE_LSFGVK=1
unset VICTORY_FFX_FG MLFG_UPGRADE FSR_FG_WATERMARK
# Upstream's own frame generation (b76f277, VICTORY_FIDELITYFX_FRAMEGEN=1 on
# FSR 4's frames) stays for the trees that read it (coast-next).
/usr/bin/grep -rqs VICTORY_FIDELITYFX_FRAMEGEN "$HERE/coasting/$TREE/crates" || unset VICTORY_FIDELITYFX_FRAMEGEN
if [ "$TREE" = fg ]; then
  # Frame generation reads what the title gives its Series S upscaler: the
  # build refuses it on Series X ("VICTORY_FRAMEGEN requires Series S").
  [ "${VICTORY_CONSOLE:-series-s}" = series-s ] && def VICTORY_FRAMEGEN=1
  def VICTORY_FFX_FG_DIR="$(winpath "$DATA/fidelityfx-2.4.0")"
else
  unset VICTORY_FFX_FG_DIR VICTORY_FRAMEGEN
fi
def VICTORY_LOG=info
def VICTORY_OUTPUT=1920x1080          # run.sh: 2560x1440; 1080p as the other launchers here
if [ "$SETTINGS" = upstream ]; then
  # The mouse stays free, as in the other launchers (the tree's default grabs it).
  for kv in PANEL=1 ONE_PAD=0 PAD_FOCUS=1 KEYBOARD_EVENTS=1 NATIVE_INPUT=0; do
    def "VICTORY_$kv"
  done
  def VICTORY_NATIVE_KEYS="$(winpath "$HERE/coasting/$TREE/config/native-keys.default.txt")"
  # NOSAM=0: without it (the RDNA3 fork's default there: less flicker on RX 7000).
  if [ "${NOSAM:-1}" = 0 ]; then
    RADV_PERFTEST="$(printf %s "${RADV_PERFTEST:-}" | tr , '\n' | /usr/bin/grep -vx nosam | paste -sd, -)"
    [ -n "$RADV_PERFTEST" ] && export RADV_PERFTEST || unset RADV_PERFTEST
  else
    case ",${RADV_PERFTEST:-}," in *,nosam,*) ;; *) export RADV_PERFTEST="${RADV_PERFTEST:+$RADV_PERFTEST,}nosam" ;; esac
  fi
else
for kv in TEXTURE_NO_WAIT=1 RELAY=2 WIDE_BACK=1 CARD_REHASH_RUNS=1 JOIN_COPIES=1 INDIRECT_WINDOW=1 \
          RELAY_COPY=1 CARD_STEPS=2 INDIRECT_BATCH=3 INDIRECT_SIZED=1 MAP_THREADS=1 TITLE_PRIORITIES=0 \
          SHOW_AFTER=1 AMBIENT=0.8 AMBIENT_MOST=2.2 AMBIENT_AIR=1.5 AMBIENT_SPECULAR=0.8,0.0 \
          AMBIENT_BLUE_FILTER=1 AMBIENT_REFLECT=1 \
          AMBIENT_REFLECT_IN=CS_TemporalResolve2_Opaque,CS_TemporalResolve1_Alpha REFLECT_SEE_THROUGH=1 \
          DSTORAGE_WORKERS=8 DSTORAGE_PRIORITY=-1 PANEL=1 ONE_PAD=0 PAD_FOCUS=1 \
          KEYBOARD_EVENTS=1 NATIVE_INPUT=0 \
          THIN=1 THIN_THREADS=10 THIN_PRIORITY=-1 JOIN_PARTS=8 UPLOAD_AHEAD=1 LAND_ECHO=0 \
          PORT_CBV=1 PORT_CONSTANTS_ORDER_ALONE=0 PORT_DESCRIPTORS=1 PORT_COPIES=1 PORT_GUARD=1 PORT_JOURNAL=1 \
          WAIT_RESIDENT=0 \
          NAN_GUARD=1 EARLY_DEPTH=1; do      # the last two: the author's measured run (README)
  def "VICTORY_$kv"
done
def VICTORY_NATIVE_KEYS="$(winpath "$HERE/coasting/repo/config/native-keys.default.txt")"
# 500 ms in the fork; 50 measured better here with a cold cache (run-victory.sh).
def VICTORY_PIPELINE_WAIT_MS=50
fi

case "${1:-}" in
  shaders) set -- shaders "$(winpath "$GAME/shaders.rpf")" ;;
  warm) set -- warm --used; [ "$SETTINGS" = upstream ] || { def VICTORY_PREPARE_PIPELINES=1; def VICTORY_PREPARE_PASSES=1; } ;;
  # Every pipeline, not only those a play used: what a tree with
  # COASTING_SETTINGS=upstream does itself before its first play.
  prepare) set -- warm ;;
  ""|--background)
    if [ "${1:-}" = --background ]; then
      shift
      PLAY=0
      export VICTORY_KEYBOARD=0
      def VICTORY_KEYS="$(seq 15 4 240 | sed 's/$/:Enter/' | paste -sd,)"
    fi
    # coasting's run.sh, "play"
    [ "$SETTINGS" = upstream ] ||
    for kv in UNIFIED_VRAM=1 UNIFIED_VRAM_MB=0 FRAME_INTERVAL_MS=0 ALIAS_RUNS=1 MIRROR_ARENA=1 \
              TEXTURE_STREAM=1 TEXTURE_REUSE=1 TEXTURE_ROOM_PERCENT=86 RIPE_BLOCKS=2 LEVELS_ON_DEMAND=0 \
              UMA_WORKING_SET=1 CARD_ROOM_FOR_BUFFERS=0 CARD_ROOM_FOR_TARGETS_SETTLE_MS=20000 \
              PREPARE_PIPELINES=1 PREPARE_PASSES=1 READY_COMPUTE=1 CARD_TEXTURES=1 CARD_STAMPS=1 CARD_ARENAS=1 \
              RECORDS=1 RECORDS_CARD=0; do
      def "VICTORY_$kv"
    done
    # UNIFIED_VRAM_MB=0 (no cap, as upstream lobomfz), not run.sh's 1024: the
    # title's write-combined block (1,277 MB, memory only the card reads) did
    # not fit under 1 GB, so the card read it from RAM over PCIe; in VRAM
    # 35.3 fps against ~30 (bench coast-vram0, no frame generation).
    # RECORDS_CARD=0, not in run.sh: with the records table (shaders read the
    # title's memory through raw chunk views, on with unified memory) in video
    # memory written by the CPU, the 3D picture is black on this RX 7900 XTX.
    # In an upload heap: picture right (VICTORY_REC_BOUNDS=0 also brings it
    # back). Records off costs ~6 fps (24.9 vs ~30, bench coast-rec-nocard).
    # FSR 4.1.2 (the RX 7000 "exact" DLL, as ./fsr4.sh) in place of the
    # game's own upscaler, Series S only (coasting branch fsr4-series-s).
    if [ "$SETTINGS" != upstream ] && [ "${VICTORY_CONSOLE:-series-s}" = series-s ]; then def VICTORY_FSR=quality; fi
    # The FidelityFX DLL's folder: the first of these that is there.
    for d in fidelityfx-4.1.2-cyboman-exact fidelityfx-2.4.0; do
      if [ -d "$DATA/$d" ]; then def VICTORY_FIDELITYFX_DIR="$(winpath "$DATA/$d")"; break; fi
    done
    [ "$SETTINGS" = upstream ] || def RADV_VUM_MIRROR_ARENA=1
    def MANGOHUD=0
    set -- run "$(winpath "$GAME/game_scarlett_master.exe")" --execute --console "${VICTORY_CONSOLE:-series-s}" ;;
esac

LOG="$DATA/last-run.log"
SESSION=
if [ "${PLAY:-1}" = 1 ] && [ "${1:-}" = run ] && [ "${VICTORY_SESSION:-1}" != 0 ]; then
  PROFILE="${COASTING_PROFILE:-coasting-$TREE}"
  SESSION="$DATA/sessions/$(date +%Y-%m-%d_%H%M%S)-$PROFILE"
  mkdir -p "$SESSION"
  echo "$PROFILE" > "$SESSION/profile"
  { echo "build: coasting/$TREE $(git -C "$HERE/coasting/$TREE" log -1 --format='%h %s' 2>/dev/null)"
    env | LC_ALL=C sort | /usr/bin/grep -a -E '^(VICTORY_|COASTING_|RADV_|MESA_|WINE)'; } > "$SESSION/settings"
  export VICTORY_FRAME_LOG="$(winpath "$SESSION/frames.csv")"
  echo "session: $SESSION"
fi
echo "log: $LOG"
status=0
# Ctrl+C in the terminal stops the game, not the report after it (a handler,
# not an ignore: the game still gets the signal).
[ -n "$SESSION" ] && trap ':' INT
"$PROTON/files/bin/wine" "$EXE" "$@" 2>&1 | tee "$LOG" || status=$?
if [ -n "$SESSION" ]; then
  gzip -c "$LOG" > "$SESSION/game.log.gz" || true
  echo
  "$HERE/victory-session.sh" "$SESSION" || true
fi
exit "$status"
