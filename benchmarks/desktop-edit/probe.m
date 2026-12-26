#include <string.h>
static int actions;
#define NX_UI_TRACE(s, kind, index)                                            \
  do {                                                                         \
    if (!strcmp(kind, "action"))                                               \
      ++actions;                                                               \
  } while (0)
#if !defined(MANUAL) && !defined(CUSTOM)
#define NX_UI_BACKGROUND 1
#endif
#include "../desktop-city/check.h"
#import "naxus_desktop.m"

#ifndef MANUAL
static NSRange implicit = {NSNotFound, 0};
static NXPart *part(NXScreen *s, int kind, NSString *title) {
  for (NXPart *p in s.parts.allValues)
    if (p.kind == kind && (!title || [p.text isEqual:title]))
      return p;
  return nil;
}
static void sample(NXScreen *s, NSString *expected, int count, int calls) {
  [s flush];
  int rows = 0;
  for (NXPart *p in s.parts.allValues)
    if (p.kind == 6)
      rows++;
  NSString *field = part(s, 4, nil).control.stringValue;
  NSString *query = ui_get(s, s.selectors[0].slot);
  NSData *data = [NSJSONSerialization
      dataWithJSONObject:@[ field, query, @(rows), @(actions) ]
                 options:0
                   error:nil];
  printf("sample %.*s\n", (int)data.length, (const char *)data.bytes);
  CHECK([field isEqual:expected] && [query isEqual:expected] && count == rows &&
        actions == calls);
  CHECK(part(s, 2, [NSString stringWithFormat:@"検索結果 %d 件", count]));
}
static id focused(NXScreen *s) {
  NSControl *c = part(s, 4, nil).control;
  CHECK([s.window makeFirstResponder:c]);
  return s.window.firstResponder;
}
static void mark(id<NSTextInputClient> e, NSString *text) {
  [e setMarkedText:text
         selectedRange:NSMakeRange(text.length, 0)
      replacementRange:implicit];
}
#ifdef CUSTOM
#import "checks.h"
#endif
static void exercise(NXScreen *s) {
  id e = focused(s);
  sample(s, @"", 3, 0);
  [e insertText:@"京" replacementRange:implicit];
  sample(s, @"京", 2, 1);
  mark(e, @"あ");
  CHECK([e hasMarkedText] && actions == 1);
  mark(e, @"");
  sample(s, @"京", 2, 1);
  for (int i = 0; i < 4; i++) {
    int before = actions;
    [e selectAll:nil];
    CHECK(NSEqualRanges([e selectedRange], NSMakeRange(0, 1)));
    mark(e, @"おお");
    mark(e, @"おおさか");
    [s flush];
    CHECK([e hasMarkedText] && actions == before &&
          part(s, 2, @"検索結果 2 件"));
    CHECK([ui_get(s, s.selectors[0].slot) isEqual:@"京"]);
    int disabled = 0;
    for (NSMenuItem *item in [NSApp.mainMenu itemWithTitle:@"編集"]
             .submenu.itemArray)
      if ([@[ @"a", @"x", @"c", @"v", @"z" ]
              containsObject:item.keyEquivalent.lowercaseString] &&
          ![e validateMenuItem:item])
        disabled++;
    CHECK(disabled == 6);
    if (i == 0)
      mark(e, @"");
    if (i == 1 || i == 2)
      [e insertText:i == 1 ? @"" : @"大阪" replacementRange:implicit];
    if (i == 3) {
      mark(e, @"大阪");
      [e unmarkText];
    }
    CHECK(![e hasMarkedText]);
    sample(s, i < 2 ? @"" : @"大阪", i < 2 ? 3 : 1, before + 1);
    [s.window makeFirstResponder:nil];
    [s flush];
    CHECK(actions == before + 1);
    e = focused(s);
    [part(s, 5, @"京で検索").control performClick:nil];
    sample(s, @"京", 2, before + 2);
    e = focused(s);
  }
  // A parent render must neither overwrite a live composition nor echo
  // an input event. Reconcile the latest model on the next clean render.
  int prior = actions;
  [e moveToEndOfLine:nil];
  mark(e, @"あ");
  [part(s, 5, @"大阪で検索").control performClick:nil];
  [s flush];
  CHECK([e hasMarkedText] && actions == prior + 1);
  CHECK([ui_get(s, s.selectors[0].slot) isEqual:@"大阪"]);
  mark(e, @"");
  CHECK(![e hasMarkedText] && actions == prior + 1);
  [s send:NXRender part:nil value:nil];
  CHECK([part(s, 4, nil).control.stringValue isEqual:@"大阪"] && actions == prior + 1);
  [part(s, 5, @"京で検索").control performClick:nil];
  [s flush];
  CHECK([part(s, 4, nil).control.stringValue isEqual:@"京"] && actions == prior + 2);
  puts("PASS parent update during composition and reconciliation");
#ifdef CUSTOM
  checkEditor(s, e);
#endif
  NXPart *old = part(s, 4, nil);
  int before = actions;
  mark(e, @"あ");
  [s send:NXDetach part:nil value:@(old.owner)];
  [s send:old.event part:old value:@"stale"];
#ifdef CUSTOM
  [e insertText:@"stale" replacementRange:implicit];
  CHECK(!((NXLineInput *)e).row);
#endif
  CHECK(actions == before && !old.control.stringValue.length &&
        s.subscriptions.count == 4);
  [s send:NXAttach part:nil value:@(old.owner)];
  [s send:NXRender part:nil value:nil];
  CHECK(s.subscriptions.count == 5 && old.control != part(s, 4, nil).control);
  e = focused(s);
  mark(e, @"あ");
  CHECK([e hasMarkedText]);
  [s.window performClose:nil];
  CHECK(s.closing && !s.window && !s.parts.count && !s.pending.count &&
        !s.outputs.count && !s.subscriptions.count && actions == before);
#ifdef CUSTOM
  CHECK(!((NXLineInput *)e).row);
#endif
  puts("PASS closed");
}
static void ready(NXScreen *s, int attempts) {
#ifdef CUSTOM
  if (!s.window.keyWindow || !NSApp.active) {
    CHECK(attempts > 0);
    if (attempts % 10 == 0) {
      [s.window makeKeyAndOrderFront:nil];
      [NSApp activate];
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{
                     ready(s, attempts - 1);
                   });
    return;
  }
#else
  (void)attempts;
#endif
  @try {
    exercise(s);
  } @catch (NSException *error) {
    fprintf(stderr, "test exception: %s\n", error.reason.UTF8String);
    exit(EXIT_FAILURE);
  }
}
#endif

@interface EditProbe : NSObject
@end
@implementation EditProbe
+ (void)load {
#ifdef MANUAL
  setenv("NX_UI_PAINT_STAGE", "4", 1);
#endif
  @autoreleasepool {
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *note) {
                  (void)note;
                  dispatch_async(dispatch_get_main_queue(), ^{
                    NXApplication *app = (id)NSApp.delegate;
                    NXScreen *s = app.screens.firstObject;
#ifdef MANUAL
                    s.window.title = @"都市検索 ｜ 独自入力";
                    [s.window makeFirstResponder:s.focusOrder.firstObject];
#else
        ready(s,50);
#endif
                  });
                }];
  }
}
@end
