// Opt-in, process-local key events. Never switch the system input source.
@import AppKit;
#import <Carbon/Carbon.h>
#include "../desktop-city/check.h"

@protocol DocumentCommands
- (NSURL *)choose:(int)command;
@end

static void panels(id<DocumentCommands> controller) {
  for (int command = 1; command <= 2; ++command) {
    __block BOOL cancelled = NO;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
      NSWindow *panel = NSApp.modalWindow;
      CHECK([panel isKindOfClass:NSSavePanel.class] && panel.visible);
      CHECK([panel isKindOfClass:NSOpenPanel.class] == (command == 1));
      cancelled = YES;
      [(NSSavePanel *)panel cancel:nil];
    });
    CHECK(![controller choose:command] && cancelled);
  }
  puts("PASS real open and save panel cancellation");
}

static void step(NSView<NSTextInputClient> *editor, int i, int retries) {
  NSString *source = editor.inputContext.selectedKeyboardInputSource;
  if (!NSApp.active || !editor.window.keyWindow || editor.window.firstResponder != editor ||
      ![source isEqual:@"com.apple.inputmethod.Kotoeri.RomajiTyping.Japanese"]) {
    if (!i && retries > 0) {
      if (retries % 10 == 0) {
        [editor.window makeKeyAndOrderFront:nil];
        [editor.window makeFirstResponder:editor];
        [NSApp activate];
      }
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
  NSString *text = [editor valueForKey:@"string"];
  BOOL ready = YES;
  switch (i) {
  case 1: ready = editor.hasMarkedText && [text isEqual:@"あ"]; break;
  case 2: ready = !editor.hasMarkedText && !text.length; break;
  case 8: ready = editor.hasMarkedText; break;
  case 9: ready = editor.hasMarkedText && [text isEqual:@"大阪"]; break;
  case 10: ready = !editor.hasMarkedText && [text isEqual:@"大阪"]; break;
  case 11: ready = [text isEqual:@"大阪\n"]; break;
  }
  if (!ready) {
    CHECK(retries > 0);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 50 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
      step(editor, i, retries - 1);
    });
    return;
  }
  if (i == 11) {
    CHECK(editor.window.documentEdited);
    [editor insertText:@"" replacementRange:NSMakeRange(0, text.length)];
    CHECK(!editor.window.documentEdited);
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
        id controller = NSApp.delegate;
        panels(controller);
        NSButton *button = [controller valueForKey:@"primary"];
        CHECK([button sendAction:button.action to:button.target]);
        CHECK([controller valueForKey:@"floating"]);
        CHECK([button sendAction:button.action to:button.target]);
        CHECK(![controller valueForKey:@"floating"]);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
          step([controller valueForKey:@"editor"], 0, 30);
        });
      }];
    }];
  }
}
@end
