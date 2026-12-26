set -eu
sdk="${NAXUS_SDK:?Set NAXUS_SDK to an absolute SDK path}"
flags=(-O2 -Wall -Wextra -fobjc-arc -fmodules -fmodules-cache-path="$PWD/modules" -I"$sdk/runtime")
xcrun clang "${flags[@]}" -c adapter.m -o adapter.o
# Pass the unmodified SDK member to the CLI's object linker.
xcrun ar -p "$sdk/lib/libnaxus_desktop.a" platform_macos.o > platform_macos.o
"$sdk/bin/naxus" build --release --link adapter.o --link platform_macos.o
xcrun clang "${flags[@]}" control.m -o appkit-control
xcrun clang -std=c11 -Wall -Wextra -Werror -I"$sdk/runtime" -c contract.c -o contract.o
xcrun clang "${flags[@]}" -framework AppKit request-quit.m contract.o "$sdk/lib/libnaxus_desktop.a" -o contract
