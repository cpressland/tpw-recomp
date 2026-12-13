#!/bin/sh
# Configure and build the native Windows host: the lifted C on pcrecomp's
# runtime/win32hle, a 64-bit program, the same host as macOS and Linux.
#
#   ./build-windows.sh            # -> build-windows/tpw.exe
#   build-windows/tpw --run       # from here, with the game in ./game
#
# Run from MSYS2's MINGW64 shell, with
#   pacman -S mingw-w64-x86_64-gcc mingw-w64-x86_64-cmake mingw-w64-x86_64-ninja \
#             mingw-w64-x86_64-pkgconf mingw-w64-x86_64-SDL2 mingw-w64-x86_64-SDL2_ttf \
#             mingw-w64-x86_64-vulkan-headers
# The DLLs the program needs from MINGW64 are copied beside it, so it also
# runs from Explorer or cmd.
set -e
cd "$(dirname "$0")"
BUILD_DIR=${BUILD_DIR:-build-windows}
PCRECOMP=${PCRECOMP:-$(cd .. && pwd)/pcrecomp}
if [ ! -f "$BUILD_DIR/build.ninja" ]; then
  # shellcheck disable=SC2086  # CMAKE_ARGS is a list of flags
  cmake -S . -B "$BUILD_DIR" -G Ninja -DPCRECOMP="$PCRECOMP" $CMAKE_ARGS
fi
cmake --build "$BUILD_DIR" "$@"
ldd "$BUILD_DIR/tpw.exe" | awk '$3 ~ /^\/mingw64\// { print $3 }' | while read -r dll; do
  cp -u "$dll" "$BUILD_DIR/"
done
