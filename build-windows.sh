#!/bin/sh
# Configure and build the native Windows host: the lifted C on pcrecomp's
# runtime/win32hle, a 64-bit program, the same host as macOS and Linux.
#
#   ./build-windows.sh            # -> build-windows/tpw.exe
#   build-windows/tpw --run       # from here, with the game in ./game
#
# Run from MSYS2's UCRT64 shell, with
#   pacman -S mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja \
#             mingw-w64-ucrt-x86_64-pkgconf mingw-w64-ucrt-x86_64-sdl2-compat \
#             mingw-w64-ucrt-x86_64-sdl2-ttf mingw-w64-ucrt-x86_64-vulkan-headers
# The DLLs the program needs from UCRT64 are copied beside it, so it also
# runs from Explorer or cmd.
set -e
: "${MINGW_PREFIX:?run this from MSYS2's UCRT64 shell}"
cd "$(dirname "$0")"
BUILD_DIR=${BUILD_DIR:-build-windows}
PCRECOMP=${PCRECOMP:-$(cd .. && pwd)/pcrecomp}
if [ ! -f "$BUILD_DIR/build.ninja" ]; then
  # shellcheck disable=SC2086  # CMAKE_ARGS is a list of flags
  cmake -S . -B "$BUILD_DIR" -G Ninja -DPCRECOMP="$PCRECOMP" $CMAKE_ARGS
fi
cmake --build "$BUILD_DIR" "$@"
# MSYS2's SDL2 is sdl2-compat, which opens SDL3.dll itself: ldd does not name it.
cp -u "$MINGW_PREFIX/bin/SDL3.dll" "$BUILD_DIR/"
ldd "$BUILD_DIR/tpw.exe" "$BUILD_DIR/SDL3.dll" | awk -v p="$MINGW_PREFIX/" 'index($3, p) == 1 { print $3 }' | while read -r dll; do
  cp -u "$dll" "$BUILD_DIR/"
done
