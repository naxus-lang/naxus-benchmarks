// Link the packaged adapter itself. No runtime implementation or trace macros.
@import AppKit;
#include "../desktop-city/check.h"

@interface ArchiveProbe : NSObject
@end
@implementation ArchiveProbe
+ (void)load {
  @autoreleasepool {
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil queue:nil usingBlock:^(NSNotification *note) {
      (void)note;
      dispatch_async(dispatch_get_main_queue(), ^{
        NSWindow *window = nil;
        for (NSWindow *candidate in NSApp.windows)
          if ([candidate.title isEqual:@"Naxus"] && candidate.visible)
            window = candidate;
        NSControl *field = (id)window.initialFirstResponder;
        CHECK(field && [window makeFirstResponder:field]);
        BOOL custom = getenv("NX_UI_PAINT_STAGE") != NULL;
        CHECK([field isKindOfClass:NSClassFromString(custom ? @"NXLineInput" : @"NXInput")]);
        id<NSTextInputClient> editor = (id)window.firstResponder;
        CHECK([editor conformsToProtocol:@protocol(NSTextInputClient)]);
        NSRange implicit = NSMakeRange(NSNotFound, 0);
        [editor insertText:@"京" replacementRange:implicit];
        dispatch_async(dispatch_get_main_queue(), ^{
          CHECK([field.stringValue isEqual:@"京"]);
          BOOL found = NO;
          for (NSView *view in window.contentView.subviews)
            if ([view isKindOfClass:NSTextField.class] &&
                [((NSTextField *)view).stringValue isEqual:@"検索結果 2 件"])
              found = YES;
          CHECK(found);
          [editor setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0) replacementRange:implicit];
          CHECK(editor.hasMarkedText);
          [window performClose:nil];
          CHECK(!field.window && !field.target && !field.stringValue.length);
          puts("PASS SDK archive");
        });
      });
    }];
  }
}
@end
