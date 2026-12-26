// Opt-in. Only the test application's local event queue receives these keys.
#import "../desktop-city/check.h"
#import "naxus_desktop_multiline.h"
#import "naxus_macos_loop.h"
#import <Carbon/Carbon.h>

static int changes;
@interface Listener : NSObject
@end
@implementation Listener
- (void)changed:(id)sender {
  ++changes;
}
@end

static const int64_t tag = 0x4e583138;
static void step(NXMultilineInput *e, NSUInteger i, int waits) {
  NSTextInputContext *ctx = e.inputContext;
  if (!NSApp.active || !e.window.keyWindow || e.window.firstResponder != e ||
      ctx != NSTextInputContext.currentInputContext ||
      ![ctx.selectedKeyboardInputSource
          isEqual:@"com.apple.inputmethod.Kotoeri.RomajiTyping.Japanese"]) {
    fprintf(stderr, "Japanese IME unavailable at %lu (%s)\n", (unsigned long)i,
            ctx.selectedKeyboardInputSource.UTF8String ?: "unknown");
    exit(2);
  }
  const CGKeyCode keys[] = {kVK_ANSI_A, kVK_Escape, kVK_ANSI_O, kVK_ANSI_O,
                            kVK_ANSI_S, kVK_ANSI_A, kVK_ANSI_K, kVK_ANSI_A,
                            kVK_Space,  kVK_Return, kVK_Return};
  NXEditBuffer *b = e.row.buffer;
  NSString *prefix = @"旅 Kyoto\n次の駅は ";
  BOOL ready = YES;
  switch (i) {
  case 1:
    ready = e.hasMarkedText && [b.text hasSuffix:@"あ"];
    break;
  case 2:
    ready = !e.hasMarkedText && [b.text isEqual:prefix] && changes == 0;
    break;
  case 8:
    ready = e.hasMarkedText;
    break;
  case 9:
    ready = e.hasMarkedText && [b.text hasSuffix:@"大阪"];
    break;
  case 10:
    ready = !e.hasMarkedText &&
            [b.text isEqual:[prefix stringByAppendingString:@"大阪"]] &&
            changes == 1;
    break;
  case 11:
    ready = [b.text hasSuffix:@"大阪\n"] && changes == 2;
    break;
  }
  if (!ready) {
    if (!waits) {
      fprintf(stderr, "step=%lu marked=%lu changes=%d\n", (unsigned long)i,
              (unsigned long)b.marked.length, changes);
      exit(1);
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 50 * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{
                     step(e, i, waits - 1);
                   });
    return;
  }
  if (i == 9) {
    CHECK(changes == 0);
    [e.window setContentSize:NSMakeSize(105, 70)];
    CHECK(e.hasMarkedText && [b.text hasSuffix:@"大阪"]);
    NSRect screen = [e firstRectForCharacterRange:NSMakeRange(b.cursor, 0)
                                      actualRange:NULL];
    NSRect rect = [e convertRect:[e.window convertRectFromScreen:screen]
                        fromView:nil];
    CHECK(NSContainsRect(e.bounds, rect) &&
          NSEqualRects(rect, e.row.caret.frame));
    CHECK([e characterIndexForPoint:screen.origin] == b.cursor);
  }
  if (i == 11) {
    puts("PASS Apple IME Escape, conversion, resize, candidate rect, commit, "
         "newline");
    nx_mac_stop();
    return;
  }
  for (int down = 1; down >= 0; down--) {
    CGEventRef raw = CGEventCreateKeyboardEvent(NULL, keys[i], down);
    CHECK(raw);
    CGEventSetFlags(raw, 0);
    CGEventSetIntegerValueField(raw, kCGEventSourceUserData, tag);
    NSEvent *event = [NSEvent eventWithCGEvent:raw];
    CFRelease(raw);
    CHECK(event);
    [NSApp postEvent:event atStart:NO];
  }
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 90 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
                   step(e, i + 1, 30);
                 });
}
int main(void) {
  @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    if (CGEventSourceSecondsSinceLastEventType(
            kCGEventSourceStateHIDSystemState, kCGAnyInputEventType) < 2)
      return 2;
    NSWindow *w =
        [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 400, 150)
                                    styleMask:NSWindowStyleMaskTitled
                                      backing:NSBackingStoreBuffered
                                        defer:NO];
    w.releasedWhenClosed = NO;
    w.title = @"Naxus 複数行 IME 試験";
    NXMultilineInput *e =
        [[NXMultilineInput alloc] initWithFrame:w.contentView.bounds];
    e.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    [w.contentView addSubview:e];
    [e applyModel:@"旅 Kyoto\n次の駅は "];
    [e moveRight:nil];
    Listener *listener = [Listener new];
    e.target = listener;
    e.action = @selector(changed:);
    [NSEvent
        addLocalMonitorForEventsMatchingMask:NSEventMaskKeyDown |
                                             NSEventMaskKeyUp |
                                             NSEventMaskLeftMouseDown
                                     handler:^NSEvent *(NSEvent *event) {
                                       if (!event.CGEvent ||
                                           CGEventGetIntegerValueField(
                                               event.CGEvent,
                                               kCGEventSourceUserData) != tag)
                                         exit(2);
                                       return event;
                                     }];
    [w makeKeyAndOrderFront:nil];
    CHECK([w makeFirstResponder:e]);
    [NSApp activate];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{
                     step(e, 0, 30);
                   });
    [NSApp run];
    [e disconnectInput];
    [w close];
  }
  return 0;
}
