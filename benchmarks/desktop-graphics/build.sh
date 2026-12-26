set -eu
: "${NAXUS_SDK:?Absolute development SDK path required}"
out="${1:-out/m312}"
mkdir -p "$out"
cp "$(dirname "$0")"/*.{m,h,nx,toml} "$out/"
cd "$out"
export CLANG_MODULE_CACHE_PATH="$PWD/modules"
link=(--link surface.o)
if [[ "${NX_OBSERVE:-0}" = 1 ]]; then
  extra=(-DNX_OBSERVE -mmacosx-version-min=14.4 observe.m)
  link+=(--link observe.o)
else
  extra=(-mmacosx-version-min=14)
fi
xcrun clang -isysroot "$(xcrun --show-sdk-path)" "${extra[@]}" -O2 -Wall -Wextra -fobjc-arc -fmodules -c host.m painter.m gpu.m verify.m window.m surface.m
"$NAXUS_SDK/bin/naxus" build --release --link host.o --link painter.o --link gpu.o --link verify.o --link window.o "${link[@]}"
otool -L out/release/desktop-graphics
