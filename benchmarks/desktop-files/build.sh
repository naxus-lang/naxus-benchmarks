#!/bin/bash
set -eu
: "$NAXUS_SDK"
dest="$1"
mkdir "$dest"
cp "$(dirname "$0")"/*.{m,h,nx,toml} "$dest/"
cd "$dest"
export CLANG_MODULE_CACHE_PATH="$PWD/modules"
(sw_vers; uname -m; xcrun clang --version; xcrun --show-sdk-version) > system.txt
(cd "$NAXUS_SDK" && shasum -a 256 --quiet -c SHA256SUMS &&
  shasum -a 256 bin/naxus-compiler && bin/naxus --version) > sdk.txt
cat sdk.txt
"$NAXUS_SDK/bin/naxus" check
compile() {
  xcrun clang -isysroot "$(xcrun --show-sdk-path)" -mmacosx-version-min=14 \
    -Wall -Wextra -Werror -fobjc-arc -fmodules -c "$@"
}
compile -O2 host.m bridge.m
"$NAXUS_SDK/bin/naxus" build --release --link host.o --link bridge.o
otool -L out/release/desktop-files > links.txt
shasum -a 256 *.{m,h,nx,toml} out/release/desktop-files > build.sha256
mkdir documents
printf '旅のメモ\n\n京都で途中下車\n大阪で夕食\n' > documents/旅のメモ.txt

for mode in debug release; do
  mkdir "$mode"
  cp *.{m,h,nx,toml} "$mode/"
  (
    cd "$mode"
    if test "$mode" = debug; then
      compile -O0 -DNX_NOTE_TEST host.m bridge.m exercise.m
      "$NAXUS_SDK/bin/naxus" build --link host.o --link bridge.o --link exercise.o
    else
      compile -O2 -DNX_NOTE_TEST host.m bridge.m exercise.m
      "$NAXUS_SDK/bin/naxus" build --release --link host.o --link bridge.o --link exercise.o
    fi
  )
done
