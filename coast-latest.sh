#!/usr/bin/env bash
# Profile: upstream lobomfz/VIctory-xmem 109cdb5 (2026-11-29, coasting/latest),
# the newest: the fast paths of ca97da2 (./coast-upstream.sh) are no longer
# settings but the code's defaults, with its own allocator, pipelines prepared
# from the game's files before the first play (several minutes, about 6 GiB in
# the cache, once) and a newer driver patch (coasting/deps/mesa-inst-latest).
# Series X, the game's own upscaling, no frame generation. Its own shader
# cache, victory-data/cache-latest. Built with ./coasting-build.sh latest.
#   ./coast-latest.sh               ray tracing off (as its author's 44 fps at 1080p, RX 9070 XT)
#   COAST_RT=1 ./coast-latest.sh    ray tracing on (its run.sh's default: VICTORY_BVH_BUILDER=1
#       and VICTORY_BVH_IN_PLACE=1)
#   VICTORY_FSR_4K=quality|balanced|performance ./coast-latest.sh    FSR 4 to 3840x2160 (Series X only)
# Every play is a session with its frame rate at exit: see victory-play-coasting.sh.
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export COASTING_PROFILE="${COASTING_PROFILE:-coast-latest}"
export COASTING_TREE="${COASTING_TREE:-latest}"
export COASTING_MESA="${COASTING_MESA:-mesa-inst-latest}"
export COASTING_SETTINGS="${COASTING_SETTINGS:-upstream}"
export VICTORY_CACHE_PATH="${VICTORY_CACHE_PATH:-$HERE/victory-data/cache-latest}"
export MESA_SHADER_CACHE_DIR="${MESA_SHADER_CACHE_DIR:-$HERE/victory-data/cache-mesa-latest}"
export VICTORY_CONSOLE="${VICTORY_CONSOLE:-series-x}"
if [ "${COAST_RT:-0}" = 1 ]; then
  export VICTORY_BVH_BUILDER="${VICTORY_BVH_BUILDER:-1}" VICTORY_BVH_IN_PLACE="${VICTORY_BVH_IN_PLACE:-1}"
else
  export VICTORY_BVH_BUILDER="${VICTORY_BVH_BUILDER:-0}"
fi
exec "$HERE/victory-play-coasting.sh" "$@"
