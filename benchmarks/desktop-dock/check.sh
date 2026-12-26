#!/bin/bash
set -eu
cd "$1"
shasum -a 256 --quiet -c build.sha256
for mode in debug release; do
  executable="$PWD/$mode/out/$mode/desktop-dock"
  trial=$(mktemp -d "$PWD/$mode/trial.XXXXXXXX")
  echo "$mode"
  if ! (cd "$trial" && "$executable") > "$trial/result.log" 2>&1; then
    cat "$trial/result.log"
    exit 1
  fi
  cat "$trial/result.log"
  if grep -q 'NSTextLayoutManagerBreakOnNilContentManager' "$trial/result.log"; then
    exit 1
  fi
done
