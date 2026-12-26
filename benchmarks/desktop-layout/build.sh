set -eu
: "${NAXUS_SDK:?Absolute SDK path required}"
dest="${1:?New build directory required}"
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
src=$(dirname "$0")
cp "$src"/*.{m,h,nx,toml} "$src"/../desktop-graphics/{scene.h,surface.h,surface.m} "$dest/"
cd "$dest"
export CLANG_MODULE_CACHE_PATH="$PWD/modules" TMPDIR="$PWD/tmp/"
mkdir "$TMPDIR"
(cd "$NAXUS_SDK" && shasum -a 256 --quiet -c SHA256SUMS &&
 shasum -a 256 bin/naxus-compiler && bin/naxus --version) > sdk.txt
cat sdk.txt
(sw_vers; uname -m; xcrun clang --version) > system.txt
xcrun clang -isysroot "$(xcrun --show-sdk-path)" -mmacosx-version-min=14 \
 -O2 -Wall -Wextra -Werror -fobjc-arc -fmodules -c host.m rows.m surface.m
"$NAXUS_SDK/bin/naxus" build --release --link host.o --link rows.o --link surface.o
shasum -a 256 *.{m,h,nx,toml} out/release/desktop-layout > build.sha256
