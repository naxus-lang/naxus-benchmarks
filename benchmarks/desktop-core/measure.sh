#!/bin/bash
# Compare two development SDKs in one exclusive session. Keep the raw pairs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=${1:?baseline SDK}
current=${2:?candidate SDK}
out=${3:?fresh absolute output directory}
mkdir "$out"
for name in base current; do
  sdk=$base
  if test "$name" = current; then sdk=$current; fi
  (cd "$sdk" && shasum -a 256 --quiet -c SHA256SUMS && shasum -a 256 bin/naxus-compiler)
  /usr/bin/clang -O2 -fobjc-arc -fmodules -fmodules-cache-path="$out/modules" \
    -Wall -Wextra -Werror -Wno-unused-function -I "$sdk/runtime" \
    "$here/latency.m" "$sdk/lib/libnaxus_desktop.a" -o "$out/$name"
done
cd "$out"
for round in {1..11}; do
  pair="base current"
  if test $((round % 2)) = 0; then pair="current base"; fi
  for name in $pair; do
    "./$name" | awk -v name="$name" -v r="$round" '{print name, r, $0}'
  done
done > paired.txt

for round in {1..11}; do
  pair="base current"
  if test $((round % 2)) = 0; then pair="current base"; fi
  for length in 60 60000; do
    for readback in 0 1; do
      for name in $pair; do
        "./$name" --isolated "$length" "$readback" |
          awk -v name="$name" -v r="$round" '{print name, r, NR, $0} END{if(NR!=3)exit 1}'
      done
    done
  done
done > isolated.txt

echo 'SDK UTF16 snapshot p50_ns p95_ns p99_ns live_blocks live_bytes'
for length in 60 60000; do
  for readback in 0 1; do
    for name in base current; do
      printf '%s %d %d' "$name" "$length" "$readback"
      for col in 5 6 7 8 9; do
        awk -v n="$name" -v l="$length" -v s="$readback" -v c="$col" \
          '$1==n && $3==l && $4==s{print $c}' paired.txt | sort -n |
          awk 'NR==6{printf " %d",$0} END{if(NR!=11)exit 1}'
      done
      echo
    done
  done
done

# Count allocation events outside the timed runs. Retained blocks and
# events answer different questions. Lite logging loses freed entries.
count_allocations() (
  name=$1
  length=$2
  readback=$3
  prefix="$name-$length-$readback"
  mkfifo "$prefix.fifo"
  exec 3<>"$prefix.fifo"
  MallocStackLogging=full MallocStackLoggingNoCompact=1 MallocStackLoggingDirectory="$out" \
    "./$name" "$length" "$readback" <&3 > "$prefix.out" 2> "$prefix.log" &
  pid=$!
  trap 'printf aa >&3; wait "$pid" || true; exec 3>&-; unlink "$prefix.fifo"' EXIT
  for stage in ready complete; do
    for i in {1..100}; do
      if grep -q "^$stage" "$prefix.out"; then break; fi
      sleep 0.05
    done
    grep -q "^$stage" "$prefix.out"
    malloc_history "$pid" -allEvents -noContent > "$prefix.$stage"
    printf x >&3
  done
  wait "$pid"
  trap - EXIT
  exec 3>&-
  unlink "$prefix.fifo"
  grep -q '^FREE' "$prefix.complete"
  before=$(grep -c '^ALLOC ' "$prefix.ready")
  after=$(grep -c '^ALLOC ' "$prefix.complete")
  echo "$name $length $readback allocations $((after - before))"
)
for length in 60 60000; do
  for readback in 0 1; do
    for name in base current; do
      count_allocations "$name" "$length" "$readback"
    done
  done
done
