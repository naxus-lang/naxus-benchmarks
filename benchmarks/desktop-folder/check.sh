#!/bin/bash
set -eu
cd "$1"
shasum -a 256 --quiet -c build.sha256
for mode in debug release; do
  executable="$PWD/$mode/out/$mode/desktop-folder"
  trial=$(mktemp -d "$PWD/$mode/trial.XXXXXXXX")
  echo "$mode"
  (cd "$trial" && "$executable")
done
