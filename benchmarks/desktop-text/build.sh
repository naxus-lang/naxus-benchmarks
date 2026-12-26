set -eu
: "${NAXUS_SDK:?Absolute path to the development SDK required}"
dest="${1:?New output directory required}"
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
cp "$(dirname "$0")"/*.{m,h,nx,toml} "$dest/"
cd "$dest"
export CLANG_MODULE_CACHE_PATH="$PWD/modules"
(sw_vers; uname -m; xcrun clang --version; xcrun --show-sdk-version) > system.txt
(cd "$NAXUS_SDK" && shasum -a 256 --quiet -c SHA256SUMS &&
  shasum -a 256 bin/naxus-compiler && bin/naxus --version) > sdk.txt
xcrun clang -isysroot "$(xcrun --show-sdk-path)" -mmacosx-version-min=14 \
  -O2 -Wall -Wextra -fobjc-arc -fmodules -c host.m layout.m
"$NAXUS_SDK/bin/naxus" build --release --link host.o --link layout.o
otool -L out/release/desktop-text > links.txt
shasum -a 256 *.{m,h,nx,toml} out/release/desktop-text > build.sha256
cat sdk.txt links.txt
