#!/bin/bash
set -eu
cd "$1"
shasum -a 256 --quiet -c build.sha256
for mode in debug release; do
  (
    cd "$mode"
    unset NX_NOTE_DISCARD
    "./out/$mode/desktop-files"
    NX_NOTE_DISCARD=1 "./out/$mode/desktop-files"
  )
done
