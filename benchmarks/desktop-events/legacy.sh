set -eu
sdk="${NAXUS_SDK:?Set NAXUS_SDK to an absolute SDK path}"
"$sdk/bin/naxus-compiler" compile handler/main.nx -o callback.ll
# ADR 0067 has no C export. Only rename the SDK entry in this isolated probe.
python3 - <<'PY'
from pathlib import Path
path = Path("callback.ll")
ir = path.read_text()
entry = "define i32 @main()"
if ir.count(entry) != 1 or ir.count("@main(") != 1:
    raise SystemExit("Unexpected SDK entry")
path.write_text(ir.replace(entry, "define i32 @probe_event()"))
PY
xcrun clang -O2 -Wno-override-module -c callback.ll -o callback.o
xcrun clang -O2 -Wall -Wextra -fobjc-arc -fmodules -fmodules-cache-path="$PWD/modules" -c host.m -o host.o
"$sdk/bin/naxus" build --release --link host.o --link callback.o
xcrun clang -O2 -Wall -Wextra -fobjc-arc -fmodules -fmodules-cache-path="$PWD/modules" control.m -o appkit-control
