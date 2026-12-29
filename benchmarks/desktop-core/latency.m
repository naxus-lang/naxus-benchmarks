// Same macOS client, input and history depth for both SDKs. No window,
// typesetter or rasterization. Time the edit and delivery of an immutable
// snapshot separately. Run malloc_history in a separate, untimed process.
#import "naxus_ui_edit.h"
#include "../desktop-city/check.h"
#include <malloc/malloc.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int compare(const void *a, const void *b) {
  uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
  return (x > y) - (x < y);
}

static uint64_t now(void) {
  return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
}

enum { Count = 128 };
static void edits(NSUInteger length, BOOL readback, BOOL allocations) {
  NSString *source = [@"" stringByPaddingToLength:length withString:@"日本abc\n" startingAtIndex:0];
  NXEditBuffer *buffer = [NXEditBuffer new];
  [buffer reset:source];
  NSUInteger cursor = source.length / 2;
  [buffer move:cursor extend:NO];
  malloc_statistics_t before, after;
  uint64_t latency[Count];
  malloc_zone_statistics(NULL, &before);
  if (allocations) {
    puts("ready");
    fflush(stdout);
    CHECK(getchar() != EOF);
  }
  for (NSUInteger i = 0; i < Count; ++i) {
    @autoreleasepool {
      uint64_t begin = now();
      BOOL changed = [buffer replace:NSMakeRange(NSNotFound, 0) with:@"京"
                                mark:NO selection:NSMakeRange(0, 0)];
      NSUInteger n = readback ? buffer.text.length : 0;
      latency[i] = now() - begin;
      CHECK(changed && (!readback || n == length + i + 1));
    }
  }
  if (allocations) {
    puts("complete");
    fflush(stdout);
    CHECK(getchar() != EOF);
  }
  malloc_zone_statistics(NULL, &after);
  CHECK(buffer.past.count == Count && buffer.cursor == cursor + Count);
  for (NSUInteger i = 0; i < Count; ++i)
    CHECK([buffer restore:NO]);
  CHECK([buffer.text isEqual:source] && buffer.cursor == cursor);
  for (NSUInteger i = 0; i < Count; ++i)
    CHECK([buffer restore:YES]);
  CHECK(buffer.text.length == length + Count);
  qsort(latency, Count, sizeof(*latency), compare);
  printf("%lu %d %llu %llu %llu %lld %lld\n", (unsigned long)length, readback,
         latency[Count / 2], latency[Count * 95 / 100], latency[Count * 99 / 100],
         (long long)after.blocks_in_use - before.blocks_in_use,
         (long long)after.size_in_use - before.size_in_use);
}

int main(int argc, char **argv) {
  @autoreleasepool {
    if (argc == 4 && strcmp(argv[1], "--isolated") == 0) {
      // A prior long document can change which allocation sizes are
      // already resident. Keep both first-use and repeated samples.
      for (int repetition = 0; repetition < 3; ++repetition)
        @autoreleasepool {
          edits(strtoul(argv[2], NULL, 10), atoi(argv[3]) != 0, NO);
        }
    } else if (argc == 3) {
      edits(strtoul(argv[1], NULL, 10), atoi(argv[2]) != 0, YES);
    } else {
      CHECK(argc == 1);
      for (int readback = 0; readback < 2; ++readback) {
        @autoreleasepool { edits(60, readback, NO); }
        @autoreleasepool { edits(60000, readback, NO); }
      }
    }
  }
}
