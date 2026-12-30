#!/bin/bash
# Run with a fresh output directory and an SDK from the same revision.
set -euo pipefail
sdk=${NAXUS_SDK:?development SDK required}
out=${1:?fresh, absolute output directory}
here=$(cd "$(dirname "$0")" && pwd)
src="${NAXUS_COMPILER:-$here/../../../naxus/compiler}/desktop-core"
mkdir "$out"
(cd "$sdk" && shasum -a 256 --quiet -c SHA256SUMS)
mkdir -p "$out/app/src"
python3 -B - "$src/../scripts/bootstrap/build-workspace.py" "$out" "$sdk" <<'PY'
from pathlib import Path
import runpy
import sys
runpy.run_path(sys.argv[1])["prepare_desktop_core"](Path(sys.argv[2]), Path(sys.argv[3]))
PY
cmp "$out/desktop-core/src/reactive-policy.nx" "$sdk/packages/@naxus/reactive/reactive-policy.nx"
cp "$here/trace.nx" "$out/app/src/main.nx"
printf '[packages]\ndesktop-core="desktop-core"\napp="app"\n' > "$out/naxus.workspace.toml"
printf 'name="app"\nversion="1"\n[dependencies]\ndesktop-core="workspace:desktop-core"\n' > "$out/app/naxus.toml"

# Check source, generated IR, undefined symbols and actual load commands.
# A missing input or a broken inspection utility also fails the check.
independent() {
  local status=0
  grep -Eno 'Foundation|AppKit|Metal|QuartzCore|CoreText|CoreGraphics|objc_|NS[A-Z]|MTL[A-Z]|CF[A-Z]|CG[A-Z]|CT[A-Z]' "$@" || status=$?
  test "$status" = 1
}
independent "$out"/desktop-core/src/*.nx "$sdk/packages/@naxus/reactive/reactive-policy.nx" "$here/trace.nx"
printf 'struct NSRange {}\n' > "$out/forbidden.nx"
printf 'declare ptr @objc_msgSend(ptr, ptr)\n' > "$out/forbidden.ll"
for bad in "$out"/forbidden.*; do
  if independent "$bad" >/dev/null; then exit 1; fi
done

for mode in debug release; do
  set --
  opt=0
  suffix=_debug
  if test "$mode" = release; then set -- --release; opt=2; suffix=; fi
  (cd "$out/desktop-core" && "$sdk/bin/naxus" build "$@" && "$sdk/bin/naxus" test "$@")
  (cd "$out/app" && "$sdk/bin/naxus" build "$@")
  product="$out/.naxus/out/app/$mode/app"
  module="$out/.naxus/out/desktop-core/$mode/desktop-core.nxi"
  nm -u "$module.o" "$product" > "$out/$mode.symbols"
  otool -L "$product" > "$out/$mode.deps"
  independent "$module.ll" "$out/.naxus/cache/app/main.ll" "$out/$mode.symbols" "$out/$mode.deps"
  # Check the whole dependency list even for an unfamiliar framework name.
  awk 'NR>1 && $1 != "/usr/lib/libSystem.B.dylib" {exit 1} END{if (NR!=2) exit 1}' "$out/$mode.deps"
  # Rows read by the adapter are private to these builds. Keep this in
  # sync with NXDeclarationRow, NXChangeRow and NXSelectionRow.
  grep -Fq '%row.Declaration = type { ptr, i32 }' "$module.ll"
  grep -Fq '%row.Change = type { ptr, i32, i32, i32, i32, i32, i32, double }' "$module.ll"
  grep -Fq '%row.Selection = type { i32, i32, i32, i32, i32, i32, double }' "$module.ll"
  # Mount generations and subscription tokens must survive the int width change.
  grep -Fq '%row.Mount = type { i32, i32, i64, i32, i32 }' "$module.ll"
  grep -Fq '%row.Subscription = type { i32, i64 }' "$module.ll"
  grep -Fq 'call i1 @ReactivePolicy.deliver$.boolean.boolean.boolean(' "$module.ll"
  "$product" > "$out/$mode.common"
  /usr/bin/clang -O"$opt" -fmodules -fobjc-arc -fmodules-cache-path="$out/modules" \
    -Wall -Wextra -Werror -I"$sdk/runtime" "$here/trace.m" \
    "$sdk/lib/libnaxus_desktop$suffix.a" -o "$out/$mode-mac"
  otool -L "$out/$mode-mac" > "$out/$mode.mac-deps"
  if independent "$out/$mode.mac-deps" >/dev/null; then exit 1; fi
  "$out/$mode-mac" > "$out/$mode.mac"
  diff -u "$out/$mode.common" "$out/$mode.mac"
  # A future Native application can already require the core archive.
  # Exercise both archive orders with ordinary lazy extraction.
  desktop="$sdk/lib/libnaxus_desktop$suffix.a"
  core="$sdk/lib/libnaxus_core$suffix.a"
  for first in desktop core; do
    set -- "$desktop" "$core"
    if test "$first" = core; then set -- "$core" "$desktop"; fi
    exe="$out/$mode-$first-first"
    /usr/bin/clang -O"$opt" -fmodules -fobjc-arc -fmodules-cache-path="$out/modules" \
      -fsanitize=address -Wall -Wextra -Werror -I"$sdk/runtime" "$here/trace.m" "$@" -o "$exe"
    nm -gUj "$exe" > "$exe.symbols"
    for symbol in _naxus_list_ptr_free _naxus_string_free _nx_ui_replace; do
      test "$(grep -Fxc "$symbol" "$exe.symbols")" = 1
    done
    "$exe" > "$exe.trace"
    diff -u "$out/$mode.common" "$exe.trace"
  done
  echo "PASS $mode native trace, macOS adapter and forbidden dependencies"
done
