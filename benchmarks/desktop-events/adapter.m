// Observe the SDK archive. Only the test driver knows the scenarios.
#import "naxus_platform_macos.h"
#import "naxus_macos_loop.h"
#include <stdio.h>

static atomic_ulong progress;
static unsigned long result;
static NSString *scenario;
static NSString *snapshot;
static BOOL invalid;
static __weak NSWindow *window;
static __weak NSTextField *first;
static __weak NSTextField *second;
static NSHashTable *fields, *windows;

static void compute(void *context, const atomic_bool *cancel) {
  double end = NSProcessInfo.processInfo.systemUptime + *(double *)context;
  unsigned long x = 1;
  do {
    for (int i = 0; i < 50000; ++i)
      x = x * 1664525 + 1013904223;
    atomic_fetch_add(&progress, 1);
  } while (!atomic_load(cancel) && NSProcessInfo.processInfo.systemUptime < end);
  result = x;
}

static NXReply deliver(void *context, const NXPlatformEvent *event) {
  if (!context || !NSThread.isMainThread)
    abort();
  printf("event=%d progress=%lu\n", event->kind, atomic_load(&progress));
  switch (event->kind) {
  case NXFocus:
    printf("adapter focus\n%s\n", event->field == 1 ? "first" : "second");
    break;
  case NXTextChanged:
    snapshot = [NSString stringWithUTF8String:event->text];
    printf("adapter input\n%s\n", snapshot.UTF8String);
    break;
  case NXResize:
    printf("adapter resize\nsize=%g,%g scale=%g\n", event->width, event->height, event->scale);
    break;
  case NXScale:
    printf("scale-change=%g\n", event->scale);
    break;
  case NXComplete:
    puts("adapter complete");
    if (![scenario isEqual:@"manual"]) {
      scenario = @"done";
      dispatch_async(dispatch_get_main_queue(), ^{ [window performClose:nil]; });
    }
    break;
  case NXRequestQuit:
  case NXRequestClose:
    puts(event->kind == NXRequestQuit ? "adapter quit" : "adapter close");
    if ([scenario isEqual:@"deny"]) {
      puts("adapter deny");
      return NXDeny;
    }
    if (event->kind == NXRequestQuit && [scenario hasPrefix:@"defer"]) {
      puts("adapter defer");
      return NXDefer;
    }
    puts("adapter accept");
    return NXAccept;
  case NXResolve:
    if ([scenario isEqual:@"defer-deny"]) {
      puts("adapter resume");
      return NXDeny;
    }
    puts("adapter confirm");
    return NXAccept;
  }
  return NXContinue;
}

@interface AdapterProbe : NXMacWindowHost
@property int cycle;
@property(copy) NSString *scenario;
@end

@implementation AdapterProbe
- (BOOL)closing { return state.closing; }
- (BOOL)finished { return state.finished; }
- (void)start {
  ++self.cycle;
  atomic_store(&progress, 0);
  [super start];
}
- (void)opened {
  window = self.window;
  first = self.first;
  second = self.second;
  [fields addObject:first];
  [fields addObject:second];
  [windows addObject:window];
  printf("visible=%d\n", window.visible);
  if (state.platform.background)
    [self exercise];
}
- (void)send:(NXPlatformEvent)event {
  if (state.pending && event.kind == NXRequestClose)
    puts("duplicate ignored");
  [super send:event];
}
- (void)accepted {
  printf("closing busy=%d\n", !state.finished);
  if (state.platform.background) {
    if (![snapshot isEqual:self.second.stringValue])
      invalid = YES;
    [self scaleChanged:7];
  }
  snapshot = nil;
}
- (void)completed {
  printf("worker stopped progress=%lu result=%lu\n", atomic_load(&progress), result);
  if (state.closing)
    puts("completion suppressed");
}
- (void)disposed {
  printf("cleared=%d\n", !state.failed && !first.stringValue.length && !second.stringValue.length);
  printf("closed=%d\n", !window.visible);
  [self scaleChanged:8];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 150 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
    @autoreleasepool {
      [self send:(NXPlatformEvent){.kind = NXComplete}];
      NSUInteger older = 0;
      for (NSTextField *f in fields.allObjects)
        if (f != first && f != second)
          ++older;
      for (NSTextField *f in fields.allObjects)
        if (f.stringValue.length || f.window || f.superview || f.delegate ||
            f.target || f.action || f.currentEditor || f.nextKeyView)
          invalid = YES;
      printf("cycle=%d live_windows=%lu live_fields=%lu older=%lu\n",
             self.cycle, windows.allObjects.count, fields.allObjects.count, older);
    }
    if ([self.scenario isEqual:@"repeat"] && self.cycle < 15)
      [self start];
    else
      nx_mac_stop();
  });
}
#define NX_TEST_SCALE 1
#include "exercise.inc"
@end

int probe_run(void) {
  setbuf(stdout, NULL);
  __weak AdapterProbe *owner;
  @autoreleasepool {
    fields = [NSHashTable weakObjectsHashTable];
    windows = [NSHashTable weakObjectsHashTable];
    AdapterProbe *probe = [AdapterProbe new];
    owner = probe;
    scenario = NSProcessInfo.processInfo.environment[@"M31_CASE"] ?: @"manual";
    probe.scenario = scenario;
    BOOL automatic = ![scenario isEqual:@"manual"];
    double seconds = automatic ? 0.65 : 45;
    if ([probe run:(NXPlatform){&seconds, deliver, compute, automatic}])
      return 1;
    scenario = nil;
  }
  printf("released owner=%d window=%d first=%d second=%d\n", !owner, !window, !first, !second);
  @autoreleasepool {
    NSUInteger live = fields.allObjects.count;
    printf("end fields=%lu invalid=%d\n", live, invalid);
    if (owner || window || windows.allObjects.count || invalid || snapshot || live > 1)
      return 1;
    return live ? 2 : 0;
  }
}
