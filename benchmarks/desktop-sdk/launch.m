// Exercise the uninstrumented executable in its own working directory.
@import AppKit;
#include "../desktop-city/check.h"

int main(int argc, char **argv) {
  @autoreleasepool {
    CHECK(argc == 2);
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:@(argv[1])];
    CHECK([task launchAndReturnError:NULL]);
    @try {
      NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:15];
      NSRunningApplication *app = nil;
      while (task.running && deadline.timeIntervalSinceNow > 0) {
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
        app = [NSRunningApplication runningApplicationWithProcessIdentifier:task.processIdentifier];
        if (app.finishedLaunching && app.activationPolicy == NSApplicationActivationPolicyRegular)
          break;
      }
      if (!app.finishedLaunching || !task.running)
        return 1;
      [NSThread sleepForTimeInterval:0.5];
      if (![app terminate])
        return 2;
      while (task.running && deadline.timeIntervalSinceNow > 0)
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
      if (task.running || task.terminationReason != NSTaskTerminationReasonExit || task.terminationStatus)
        return 3;
      puts("PASS standalone launch and quit");
    } @finally {
      if (task.running)
        [task terminate];
    }
  }
}
