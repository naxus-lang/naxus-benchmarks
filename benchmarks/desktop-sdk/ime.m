// Opt-in, process-local key events. Never switch the system input source.
@import AppKit;
#import <Carbon/Carbon.h>
#include "editor.h"
#include <unistd.h>

static void requireFocus(NSWindow *window) {
  NSDictionary *session = CFBridgingRelease(CGSessionCopyCurrentDictionary());
  CHECK([session[@"kCGSSessionOnConsoleKey"] boolValue] && ![session[@"CGSSessionScreenIsLocked"] boolValue]);
  CHECK(CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState, kCGAnyInputEventType) >= 2);
  CHECK(NSApp.active && NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier == getpid());
  CHECK(window.visible && window.keyWindow && NSApp.keyWindow == window && [NSApp.windows containsObject:window]);
}

static void panels(id controller) {
  for (int command = 1; command <= 2; ++command) {
    requireFocus([controller valueForKey:@"window"]);
    CHECK(!NSApp.modalWindow);
    __block BOOL cancelled = NO;
    __block int retries = 50;
    NSTimer *timer = [NSTimer timerWithTimeInterval:0.12 repeats:YES block:^(NSTimer *sender) {
      CHECK(--retries > 0);
      NSWindow *panel = NSApp.modalWindow;
      if (!panel || !panel.keyWindow)
        return;
      requireFocus(panel);
      CHECK([panel isKindOfClass:NSSavePanel.class]);
      CHECK([panel isKindOfClass:NSOpenPanel.class] == (command == 1));
      [sender invalidate];
      cancelled = YES;
      [(NSSavePanel *)panel cancel:nil];
    }];
    [NSRunLoop.mainRunLoop addTimer:timer forMode:NSModalPanelRunLoopMode];
    [NSRunLoop.mainRunLoop addTimer:timer forMode:NSRunLoopCommonModes];
    click(controller, command == 1 ? @"開く" : @"別名で保存");
    [timer invalidate];
    CHECK(cancelled && !NSApp.modalWindow);
  }
  puts("PASS real open and save panel cancellation");
}

static void step(NSView<NSTextInputClient> *editor, int i, int retries) {
  requireFocus(editor.window);
  NSString *source = editor.inputContext.selectedKeyboardInputSource;
  if (!NSApp.active || !editor.window.keyWindow || editor.window.firstResponder != editor ||
      ![source isEqual:@"com.apple.inputmethod.Kotoeri.RomajiTyping.Japanese"]) {
    if (!i && retries > 0) {
      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 150 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
        step(editor, i, retries - 1);
      });
      return;
    }
    fprintf(stderr, "Japanese IME unavailable at %d (%s) active=%d key=%d focus=%d\n",
            i, source.UTF8String ?: "unknown", NSApp.active, editor.window.keyWindow,
            editor.window.firstResponder == editor);
    exit(2);
  }
  const CGKeyCode keys[] = {kVK_ANSI_A, kVK_Escape, kVK_ANSI_O, kVK_ANSI_O,
                            kVK_ANSI_S, kVK_ANSI_A, kVK_ANSI_K, kVK_ANSI_A,
                            kVK_Space, kVK_Return, kVK_Return};
  NSString *text = [editor valueForKey:@"stringValue"];
  BOOL ready = YES;
  switch (i) {
  case 1: ready = editor.hasMarkedText && [text isEqual:@"あ"]; break;
  case 2: ready = !editor.hasMarkedText && !text.length; break;
  case 8: ready = editor.hasMarkedText; break;
  case 9: ready = editor.hasMarkedText && [text isEqual:@"大阪"]; break;
  case 10: ready = !editor.hasMarkedText && [text isEqual:@"大阪"]; break;
  case 11: ready = !editor.hasMarkedText && [text isEqual:@"大阪\n"]; break;
  }
  if (!ready) {
    CHECK(retries > 0);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 50 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
      step(editor, i, retries - 1);
    });
    return;
  }
  if (i == 11) {
    id view = screen();
    flushScreen(view);
    statusIs(view, @"未保存");
    [editor insertText:@"" replacementRange:NSMakeRange(0, text.length)];
    flushScreen(view);
    statusIs(view, @"変更なし");
    puts("PASS SDK document IME cancellation, conversion, commit and newline after rejoin");
    [NSApp terminate:nil];
    return;
  }
  for (int down = 1; down >= 0; --down) {
    CGEventRef key = CGEventCreateKeyboardEvent(NULL, keys[i], down);
    CHECK(key);
    CGEventSetFlags(key, 0);
    [NSApp postEvent:[NSEvent eventWithCGEvent:key] atStart:NO];
    CFRelease(key);
  }
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 120 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
    step(editor, i + 1, 30);
  });
}

@interface DocumentIME : NSObject
@end
@implementation DocumentIME
+ (void)load {
  @autoreleasepool {
    [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidFinishLaunchingNotification
        object:nil queue:nil usingBlock:^(NSNotification *note) {
      (void)note;
      // Enter the modal loop outside the main dispatch queue so cancellation can run.
      __block int retries = 15;
      [NSTimer scheduledTimerWithTimeInterval:0.5 repeats:YES block:^(NSTimer *timer) {
        if (CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState, kCGAnyInputEventType) < 2) {
          if (--retries)
            return;
          fprintf(stderr, "No idle interval for IME test\n");
          exit(2);
        }
        [timer invalidate];
        id controller = screen();
        NSWindow *window = [controller valueForKey:@"window"];
        requireFocus(window);
        printf("verified pid=%d window=%ld\n", getpid(), (long)window.windowNumber);
        panels(controller);
        requireFocus(window);
        id item = part(controller, 4, nil);
        moveEditor(item, window);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 2), dispatch_get_main_queue(), ^{
          requireFocus([item valueForKey:@"auxiliary"]);
          id joined = moveEditor(item, window);
          dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 2), dispatch_get_main_queue(), ^{
            step(joined, 0, 30);
          });
        });
      }];
    }];
  }
}
@end
