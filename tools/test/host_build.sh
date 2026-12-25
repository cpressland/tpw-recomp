#!/bin/sh
# Build the real host on a stand-in for the lifted code: no functions, so no
# game file is needed. It shows that src/host, CMakeLists.txt and the
# pcrecomp at app/pcrecomp.lock go together: everything compiles and links,
# and the program starts. Needs what a real build does (CMake, Ninja, SDL2,
# SDL2_ttf).
#
#   PCRECOMP=../pcrecomp tools/test/host_build.sh [OUT]      # OUT: default work/host-build
set -eu
cd "$(dirname "$0")/../.."
PC=$(cd "${PCRECOMP:?a pcrecomp checkout}" && pwd)
OUT=${1:-work/host-build}
mkdir -p "$OUT/gen"

echo '#pragma once' > "$OUT/gen/recomp_funcs.h"
cat > "$OUT/gen/recomp_dispatch.c" <<'C'
#include "recomp_types.h"
#include "recomp_funcs.h"
const recomp_dispatch_entry_t recomp_dispatch_table[] = { { 0, 0 } };
const uint32_t recomp_dispatch_count = 0;
const uint32_t tpw_entry_va = 0x00401000u;
C
cat > "$OUT/gen/recomp_target.h" <<'C'
#pragma once
#define TPW_EXE_NAME "tp.exe"
#define TPW_TITLE "Theme Park World"
#define TPW_EXE_STAMP 0u
C
cat > "$OUT/gen/won_stubs.c" <<'C'
#include "win32hle.h"
const win32hle_shim tpw_won_shims[] = { { 0, 0 } };
C

cmake -G Ninja -S . -B "$OUT/build" -DPCRECOMP="$PC" -DGEN_DIR="$(cd "$OUT/gen" && pwd)"
cmake --build "$OUT/build"
"$OUT/build/tpw" --help
