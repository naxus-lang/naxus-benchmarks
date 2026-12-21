// A separate Mach-O entry point keeps the SDK-generated main and its ABI intact.
// Exactly one call per process, including initialisation and application cleanup.
#include <stdint.h>
#include <stdio.h>
#include <time.h>

extern int app_main(void) __asm__("_main");

static int64_t now(void) {
    return (int64_t)clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
}

int timed_entry(void) {
    int64_t start = now();
    int result = app_main();
    int64_t elapsed = now() - start;
    fprintf(stderr, "main_ns=%lld\n", (long long)elapsed);
    return result;
}
