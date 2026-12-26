set -eu
sdk="${NAXUS_SDK:?Absolute development SDK path required}"
src="$(dirname "$0")/.."
out="${1:?Choose a new output directory}"
mkdir "$out"
cp "$src"/{main.nx,host.nx,host.m,painter.m,scene.h,observe.h,naxus.toml} "$src/sdk/probe.m" "$out/"
cd "$out"
(cd "$sdk" && shasum -a 256 --quiet -c SHA256SUMS && shasum -a 256 bin/naxus-compiler)
export CLANG_MODULE_CACHE_PATH="$PWD/modules"
xcrun clang -std=c11 -Wall -Wextra -Werror -x c -fsyntax-only -include "$sdk/runtime/naxus_graphics.h" /dev/null
for mode in debug release; do
  suffix=_debug
  flags=(build)
  if [[ "$mode" == release ]]; then suffix=""; flags=(build --release); fi
  for unit in platform_macos graphics_macos; do
    xcrun ar -p "$sdk/lib/libnaxus_desktop$suffix.a" "$unit.o" > "$unit.o"
    test -s "$unit.o"
  done
  xcrun clang -O2 -fobjc-arc -fmodules -Wall -Wextra -Werror -DNX_GRAPHICS_SDK -I"$sdk/runtime" -c host.m painter.m probe.m
  "$sdk/bin/naxus" "${flags[@]}" --link host.o --link painter.o --link probe.o --link platform_macos.o --link graphics_macos.o
  "out/$mode/desktop-graphics"
done
