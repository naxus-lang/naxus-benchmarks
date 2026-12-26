set -eu
sdk="${NAXUS_SDK:?development SDK required}"
out="${1:?fresh output directory required}"
mkdir "$out"
(cd "$sdk"; shasum -a 256 --quiet -c SHA256SUMS; shasum -a 256 bin/naxus-compiler)
for mode in debug release; do
  opt=-O0 suffix=_debug
  if test "$mode" = release; then opt=-O2 suffix=; fi
  /usr/bin/clang -fobjc-arc -fmodules -fmodules-cache-path="$out/modules" \
    -Wall -Wextra -Werror "$opt" -I"$sdk/runtime" "$(dirname "$0")/probe.m" \
    "$sdk/lib/libnaxus_desktop$suffix.a" -o "$out/$mode"
  "$out/$mode"
  /usr/bin/clang -fobjc-arc -fmodules -fmodules-cache-path="$out/modules" \
    -Wall -Wextra -Werror "$opt" -I"$sdk/runtime" "$(dirname "$0")/ime.m" \
    "$sdk/lib/libnaxus_desktop$suffix.a" -o "$out/ime-$mode"
done
/usr/bin/clang -fobjc-arc -fmodules -fmodules-cache-path="$out/modules" \
  -Wall -Wextra -Werror -O2 -I"$sdk/runtime" "$(dirname "$0")/demo.m" \
  "$sdk/lib/libnaxus_desktop.a" -o "$out/editor"
