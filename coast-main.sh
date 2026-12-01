#!/usr/bin/env bash
# Profile: upstream lobomfz/VIctory-xmem cd811c1 (2026-11-29, coasting/main),
# two commits past ./coast-latest.sh (109cdb5), which stays as it is to compare:
#   cd811c1  ray tracing fix (title memory below 4 GiB reached in place, spans
#            the title commits whole in place from the first shader); a pool of
#            physical pages first mapped write-combined moves to video memory
#            before its first use (log: "unified memory: a pool of physical
#            pages moved to the card before its first use")
#   fe13f18  early depth for one prepass, borderless full screen
#            (VICTORY_FULLSCREEN=1, VICTORY_FULLSCREEN_RES=WxH); the translator's
#            version goes 6 -> 7, so its shaders are translated again
# Same driver as coast-latest (coasting/deps/mesa-inst-latest: no change to the
# Mesa patch between the two). Its own caches, victory-data/cache-main and
# cache-mesa-main. Built with ./coasting-build.sh main.
#   ./coast-main.sh shaders         once: translates the game's shaders (no window)
#   ./coast-main.sh prepare         once: makes every pipeline (no window, several
#       minutes, about 6 GiB); the first play does it itself otherwise
#   ./coast-main.sh                 ray tracing off
#   COAST_RT=1 ./coast-main.sh      ray tracing on
#   VICTORY_FSR_4K=quality|balanced|performance ./coast-main.sh    FSR 4 to 3840x2160 (Series X only)
# Faces: VICTORY_REC_BOUNDS=0 by default here (our commit 250567a in the tree
# brings back the switch upstream's 2773fdf took out). With the clamp, a read
# through a record that reaches the record's length reads zero, and upstream
# issue 18 reports characters' faces wrong with it, right without it.
#   VICTORY_REC_BOUNDS=1 ./coast-main.sh    upstream's behaviour (the clamp); its
#       shaders and pipelines are other ones: "shaders" and "prepare" with the
#       same setting first, or the first play prepares them itself (minutes)
# The rest as ./coast-latest.sh, which this runs with its own names.
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export VICTORY_REC_BOUNDS="${VICTORY_REC_BOUNDS:-0}"
export COASTING_PROFILE="${COASTING_PROFILE:-coast-main}"
export COASTING_TREE="${COASTING_TREE:-main}"
export VICTORY_CACHE_PATH="${VICTORY_CACHE_PATH:-$HERE/victory-data/cache-main}"
export MESA_SHADER_CACHE_DIR="${MESA_SHADER_CACHE_DIR:-$HERE/victory-data/cache-mesa-main}"
exec "$HERE/coast-latest.sh" "$@"
