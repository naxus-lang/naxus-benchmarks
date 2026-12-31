// Exercise the uninstrumented executable in its own working directory.
@import AppKit;
#include "../desktop-city/check.h"
#include <libproc.h>

// Verify the window belongs to the process we started before requesting
// termination. Only the window number is recorded, never its contents.
static int windowNumber(pid_t pid) {
  NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
      kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
  for (NSDictionary *info in windows) {
    if ([info[(__bridge NSString *)kCGWindowOwnerPID] intValue] == pid &&
        [info[(__bridge NSString *)kCGWindowLayer] intValue] == 0)
      return [info[(__bridge NSString *)kCGWindowNumber] intValue];
  }
  return 0;
}

int main(int argc, char **argv) {
  @autoreleasepool {
    CHECK(argc == 2);
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:@(argv[1])];
    CHECK([task launchAndReturnError:NULL]);
    @try {
      NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:15];
      NSRunningApplication *app = nil;
      int number = 0;
      while (task.running && deadline.timeIntervalSinceNow > 0) {
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
        app = [NSRunningApplication runningApplicationWithProcessIdentifier:task.processIdentifier];
        if (app.finishedLaunching && app.activationPolicy == NSApplicationActivationPolicyRegular &&
            (number = windowNumber(task.processIdentifier)) > 0)
          break;
      }
      if (!app.finishedLaunching || !task.running || !number)
        return 1;
      [NSThread sleepForTimeInterval:0.5];
      char path[PROC_PIDPATHINFO_MAXSIZE] = {0};
      if (!task.running || app.processIdentifier != task.processIdentifier ||
          proc_pidpath(task.processIdentifier, path, sizeof(path)) <= 0 ||
          ![task.executableURL.path.stringByResolvingSymlinksInPath isEqual:[NSString stringWithUTF8String:path]])
        return 4;
      printf("verified pid=%d window=%d\n", task.processIdentifier, number);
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
