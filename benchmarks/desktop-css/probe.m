// Test-only observer. Link the generated module without modifying its IR.
#include <string.h>
static int actions;
#define NX_UI_TRACE(scope, kind, index) do { if (!strcmp(kind, "action")) ++actions; } while (0)
#import "naxus_desktop.m"
#include "../desktop-city/check.h"
#include "../desktop-city/geometry.h"
#include "measure.h"
@import IOSurface;

// Inspect the actual surface, including the first pixel outside the clip.
static void buttonPixels(NXScreen *s, NSControl *button) {
  if (![NSProcessInfo.processInfo.environment[@"NX_UI_PAINT_STAGE"] isEqual:@"3"])
    return;
  NXPart *p = ((NXActionView *)button).part;
  CHECK(p.buttonState && p.customPaint && button.layer.mask);
  IOSurfaceRef image = (__bridge IOSurfaceRef)s.canvas.graphics.layer.contents;
  CHECK(image && !IOSurfaceLock(image, kIOSurfaceLockReadOnly, NULL));
  int scale = s.window.backingScaleFactor;
  NXBox b = p.layout.visible;
  int x = (p.layout.frame.x + 4) * scale;
  int blue = 0;
  for (int y = 0; y < (int)IOSurfaceGetHeight(image); ++y) {
    uint32_t *row = (uint32_t *)((char *)IOSurfaceGetBaseAddress(image) +
                                 y * IOSurfaceGetBytesPerRow(image));
    if (row[x] == 0xff2563eb) {
      CHECK(y >= b.y * scale && y < (b.y + b.height) * scale);
      blue++;
    }
  }
  CHECK(!IOSurfaceUnlock(image, kIOSurfaceLockReadOnly, NULL));
  CHECK(blue >= (b.height - 3) * scale);
}

static int rowCount(NXScreen *screen) {
  int rows = 0;
  for (NXPart *part in screen.parts.allValues)
    if (part.kind == 6)
      ++rows;
  return rows;
}

static BOOL shortcut(NSWindow *window, NSString *key, BOOL shift) {
  NSEventModifierFlags flags = NSEventModifierFlagCommand;
  if (shift)
    flags |= NSEventModifierFlagShift;
  NSString *text = shift ? key.uppercaseString : key;
  NSEvent *event = [NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint
      modifierFlags:flags timestamp:0 windowNumber:window.windowNumber context:nil
      characters:text charactersIgnoringModifiers:text isARepeat:NO keyCode:([key isEqual:@"z"] ? 6 : 0)];
  return [NSApp.mainMenu performKeyEquivalent:event];
}

static void verifyShortcuts(NXScreen *screen, NSTextField *field) {
  NSTextView *editor = (id)field.currentEditor;
  NSWindow *window = screen.window;
  CHECK(window.isKeyWindow && editor == window.firstResponder);
  CHECK(editor.allowsUndo && editor.undoManager);
  int before = actions;
  editor.selectedRange = NSMakeRange(1, 0);
  CHECK(shortcut(window, @"a", NO));
  CHECK(NSEqualRanges(editor.selectedRange, NSMakeRange(0, 1)) && actions == before);

  // Verify the selectors and exchange text on an isolated pasteboard.
  NSMenu *menu = [NSApp.mainMenu itemWithTitle:@"編集"].submenu;
  for (NSString *key in @[@"c", @"x", @"v"]) {
    SEL action = NSSelectorFromString((@{@"c":@"copy:", @"x":@"cut:", @"v":@"paste:"})[key]);
    NSInteger index = [menu indexOfItemWithTarget:nil andAction:action];
    CHECK(index >= 0);
    NSMenuItem *item = [menu itemAtIndex:index];
    CHECK([item.keyEquivalent isEqual:key] && item.action == action && item.keyEquivalentModifierMask == NSEventModifierFlagCommand);
    CHECK([NSApp targetForAction:action to:item.target from:item] == editor);
  }
  NSPasteboard *board = [NSPasteboard pasteboardWithUniqueName];
  CHECK([editor writeSelectionToPasteboard:board types:editor.writablePasteboardTypes]);
  CHECK([[board stringForType:NSPasteboardTypeString] isEqual:@"京"]);
  [editor breakUndoCoalescing];
  [editor deleteBackward:nil];
  [screen flush];
  CHECK(actions == before + 1 && rowCount(screen) == 3 && !field.stringValue.length);
  CHECK(shortcut(window, @"z", NO));
  [screen flush];
  CHECK(actions == before + 2 && rowCount(screen) == 2 && [field.stringValue isEqual:@"京"]);
  [menu update];
  CHECK(shortcut(window, @"z", YES));
  [screen flush];
  CHECK(actions == before + 3 && rowCount(screen) == 3 && !field.stringValue.length);
  CHECK([editor readSelectionFromPasteboard:board type:NSPasteboardTypeString]);
  [board releaseGlobally];
  [screen flush];
  CHECK(actions == before + 4 && rowCount(screen) == 2 && [field.stringValue isEqual:@"京"]);
  CHECK(shortcut(window, @"z", NO));
  [screen flush];
  CHECK(actions == before + 5 && rowCount(screen) == 3 && !field.stringValue.length);
  CHECK(shortcut(window, @"z", YES));
  [screen flush];
  CHECK(actions == before + 6 && rowCount(screen) == 2 && [field.stringValue isEqual:@"京"]);
  editor.selectedRange = NSMakeRange(1, 0);
  [editor setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0)
       replacementRange:NSMakeRange(NSNotFound, 0)];
  [menu update];
  for (NSMenuItem *item in menu.itemArray)
    if ([@[@"a", @"x", @"c", @"v", @"z"] containsObject:item.keyEquivalent.lowercaseString])
      CHECK(!item.enabled);
  NSRange marked = editor.markedRange;
  NSString *composing = editor.string.copy;
  shortcut(window, @"z", NO);
  shortcut(window, @"z", YES);
  shortcut(window, @"a", NO);
  CHECK(editor.hasMarkedText && NSEqualRanges(editor.markedRange, marked));
  CHECK([editor.string isEqual:composing] && actions == before + 6);
  [editor setMarkedText:@"" selectedRange:NSMakeRange(0, 0)
       replacementRange:NSMakeRange(NSNotFound, 0)];
  [screen flush];
  CHECK(actions == before + 6 && rowCount(screen) == 2);
  puts("PASS edit shortcuts, private pasteboard, undo/redo and IME");
}

static void verifyComposition(NXScreen *screen, NSTextField *field) {
  NSTextView *editor = (id)field.currentEditor;
  NSRange implicit = NSMakeRange(NSNotFound, 0);
  CHECK([editor.string isEqual:@"京"] && rowCount(screen) == 2);
  int before = actions;
  // Cancel an insertion without replacing a selection.
  editor.selectedRange = NSMakeRange(1, 0);
  [editor setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0) replacementRange:implicit];
  [editor setMarkedText:@"" selectedRange:NSMakeRange(0, 0) replacementRange:implicit];
  [screen flush];
  CHECK(!editor.hasMarkedText && [field.stringValue isEqual:@"京"]);
  CHECK(actions == before && rowCount(screen) == 2);

  // Both AppKit paths can leave an empty field after replacing selected text.
  for (int mode = 0; mode < 4; ++mode) {
    editor.selectedRange = NSMakeRange(0, 1);
    [editor setMarkedText:@"おお" selectedRange:NSMakeRange(2, 0) replacementRange:implicit];
    [editor setMarkedText:@"おおさか" selectedRange:NSMakeRange(4, 0) replacementRange:implicit];
    [screen flush];
    CHECK(editor.hasMarkedText && actions == before && rowCount(screen) == 2);
    if (mode == 0)
      [editor setMarkedText:@"" selectedRange:NSMakeRange(0, 0) replacementRange:implicit];
    else if (mode == 3) {
      [editor setMarkedText:@"大阪" selectedRange:NSMakeRange(0, 2) replacementRange:implicit];
      CHECK(actions == before);
      [editor unmarkText];
    } else
      [editor insertText:mode == 1 ? @"" : @"大阪" replacementRange:implicit];
    [screen flush];
    CHECK(!editor.hasMarkedText && actions == before + 1);
    CHECK([field.stringValue isEqual:(mode >= 2 ? @"大阪" : @"")]);
    CHECK(rowCount(screen) == (mode >= 2 ? 1 : 3));
    [screen.window makeFirstResponder:nil];
    [screen flush];
    CHECK(actions == before + 1 && rowCount(screen) == (mode >= 2 ? 1 : 3));
    CHECK([screen.window makeFirstResponder:field]);
    editor = (id)field.currentEditor;
    editor.selectedRange = NSMakeRange(0, editor.string.length);
    [editor insertText:@"京" replacementRange:implicit];
    [screen flush];
    CHECK(actions == before + 2 && rowCount(screen) == 2);
    before = actions;
  }
  puts("PASS IME cancel insertion, cancel replacement, commit and blur");
}

static BOOL hitsButton(NSView *root, NSControl *button, CGFloat offset) {
  NSPoint point = NSMakePoint(NSMidX(button.frame), NSMinY(button.frame) + offset);
  return [root hitTest:[button.superview convertPoint:point toView:root.superview]] == button;
}

static void verifyViewport(NXScreen *s, NSTextField *field, NSControl *button,
                           NSString *variant) {
  BOOL scrollable = ![variant isEqual:@"clip"];
  BOOL fits = [variant isEqual:@"fit"] || [variant isEqual:@"forced"];
  NSView *root = s.window.contentView;
  NSView *doc = field.superview;
  NSScrollView *scroll = doc.enclosingScrollView;
  NSTextView *editor = (id)field.currentEditor;
  NSArray *bindings = [s.subscriptions copy];
  CHECK(doc == button.superview && doc.isFlipped && doc.clipsToBounds);
  CHECK(NSMinY(field.frame) == 0 && NSHeight(field.frame) == 36);
  CHECK(NSHeight(button.frame) == 32);
  if (fits) {
    CHECK(scroll && scroll.hasVerticalScroller == [variant isEqual:@"forced"]);
    CHECK(NSHeight(doc.frame) == 176 && NSHeight(scroll.frame) == 176);
    CHECK(NSMinY(button.frame) == 134 && hitsButton(root, button, 28));
  } else if (scrollable) {
    CHECK(scroll && scroll.hasVerticalScroller && !scroll.hasHorizontalScroller);
    CHECK(NSHeight(doc.frame) == 166 && NSHeight(scroll.frame) == 112);
    CHECK(NSMinY(button.frame) == 134 && NSHeight(NSIntersectionRect(button.bounds, button.visibleRect)) == 0);
    CHECK(!hitsButton(root, button, 8));
    buttonPixels(s, button);
    [scroll.contentView scrollToPoint:NSMakePoint(0, 38)];
    [scroll reflectScrolledClipView:scroll.contentView];
    geometry(s);
    CHECK(NSHeight(NSIntersectionRect(button.bounds, button.visibleRect)) == 16);
    CHECK(hitsButton(root, button, 8) && !hitsButton(root, button, 24));
    buttonPixels(s, button);
    [scroll.contentView scrollToPoint:NSMakePoint(0, 54)];
    [scroll reflectScrolledClipView:scroll.contentView];
    geometry(s);
    buttonPixels(s, button);
    CHECK(NSHeight(NSIntersectionRect(button.bounds, button.visibleRect)) == 32 && hitsButton(root, button, 24));
    CHECK(NSHeight(NSIntersectionRect(field.bounds, field.visibleRect)) == 0);
    [s send:NXRender part:nil value:nil];
    CHECK(field.superview == doc && button.superview == doc);
    CHECK(NSMinY(scroll.contentView.bounds) == 54);
  } else {
    CHECK(!scroll && NSHeight(doc.frame) == 68 && NSMinY(button.frame) == 44);
    CHECK(NSHeight(NSIntersectionRect(button.bounds, button.visibleRect)) == 24);
    CHECK(hitsButton(root, button, 20) && !hitsButton(root, button, 28));
  }
  buttonPixels(s, button);
  if (scrollable && scroll.hasVerticalScroller)
    scroll.scrollerStyle = NSScrollerStyleLegacy;
  for (NSNumber *width in @[@600, @340, @800, @600]) {
    [s.window setContentSize:NSMakeSize(width.doubleValue, 460)];
    [s.window displayIfNeeded];
    geometry(s);
    NSView *panel = scrollable ? scroll : doc;
    CHECK(NSMinX(panel.frame) == 16 && NSWidth(panel.frame) == width.doubleValue - 32);
    CHECK(NSWidth(field.frame) == NSWidth(doc.frame));
    if (scrollable && scroll.hasVerticalScroller)
      CHECK(NSWidth(doc.frame) == scroll.contentSize.width && NSWidth(doc.frame) < NSWidth(panel.frame));
    CHECK(field.currentEditor == editor && [editor.string isEqual:@"京"]);
    CHECK(NSEqualRanges(editor.selectedRange, NSMakeRange(0, 1)));
    CHECK([bindings isEqual:s.subscriptions]);
    CHECK(hitsButton(root, button, 12) && hitsButton(root, button, 28) == scrollable);
    if (scrollable)
      CHECK(NSMinY(scroll.contentView.bounds) == (fits ? 0 : 54));
  }
  if (scrollable && !fits) {
    buttonPixels(s, button);
    [scroll.contentView scrollToPoint:NSZeroPoint];
    NSRange implicit = NSMakeRange(NSNotFound, 0);
    editor.selectedRange = NSMakeRange(1, 0);
    int before = actions;
    [editor setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0) replacementRange:implicit];
    buttonPixels(s, button);
    [scroll.contentView scrollToPoint:NSMakePoint(0, 54)];
    [s.window setContentSize:NSMakeSize(460, 460)];
    geometry(s);
    CHECK(field.currentEditor == editor && editor.hasMarkedText && actions == before);
    buttonPixels(s, button);
    [scroll.contentView scrollToPoint:NSZeroPoint];
    [editor setMarkedText:@"" selectedRange:NSMakeRange(0, 0) replacementRange:implicit];
    CHECK(!editor.hasMarkedText && actions == before && [editor.string isEqual:@"京"]);
    buttonPixels(s, button);
    [scroll.contentView scrollToPoint:NSZeroPoint];
    [scroll reflectScrolledClipView:scroll.contentView];
    geometry(s);
    CHECK(NSHeight(NSIntersectionRect(field.bounds, field.visibleRect)) == 36 && !hitsButton(root, button, 8));
  }
  puts("PASS viewport, clipping, resize, selection and subscriptions");
}

static void verify(void) {
  NXApplication *app = (id)NSApp.delegate;
  NXScreen *s = app.screens.firstObject;
  NSString *variant = NSProcessInfo.processInfo.environment[@"NX_VARIANT"];
  if ([variant isEqual:@"measure"]) {
    measured(s);
    return;
  }
  NSTextField *field = nil;
  NSControl *button = nil, *clear = nil;
  for (NXPart *part in s.parts.allValues) {
    if (part.kind == 4)
      field = (id)part.control;
    if (part.kind == 5) {
      if (part.style)
        button = (id)part.control;
      else
        clear = (id)part.control;
    }
  }
  CHECK(field && button && clear && s.window.visible);
  CHECK(field.font.pointSize == 16 && button.font.pointSize == 14);
  CHECK(field.drawsBackground && field.backgroundColor.redComponent > 0.94);
  CHECK(fabs(field.textColor.redComponent - 24.0/255) < 0.001);
  NSButton *metrics = buttonMetrics([(id)button part]);
  CHECK(CGColorEqualToColor(metrics.layer.backgroundColor, rgbColor(@0x2563eb).CGColor));
  CHECK([metrics.attributedTitle attribute:NSForegroundColorAttributeName atIndex:0 effectiveRange:NULL]);
  CHECK([s.window makeFirstResponder:field]);
  NSTextView *editor = (id)field.currentEditor;
  editor.string = @"京";
  editor.selectedRange = NSMakeRange(0, 1);
  [s changed:field];
  [s flush];
  NSArray *bindings = [s.subscriptions copy];
  CHECK(bindings.count == 4);
  geometry(s);
  if ([@[@"scroll", @"clip", @"fit", @"forced"] containsObject:variant])
    verifyViewport(s, field, button, variant);
  else {
    BOOL column = [variant isEqual:@"column"];
    BOOL resize = [variant isEqual:@"resize"];
    NSArray *widths = resize ? @[@600, @470, @340, @780, @600] : @[@600, @340, @800, @600];
    NSDictionary *expected = @{@600:@340, @470:@270, @340:@200, @780:@460};
    for (NSNumber *width in widths) {
      [s.window setContentSize:NSMakeSize(width.doubleValue, 460)];
      [s.window displayIfNeeded];
      geometry(s);
      NSView *view = s.window.contentView;
      CHECK(NSMinX(field.frame) == 16 && NSHeight(button.frame) == 32);
      if (column) {
        CHECK(NSWidth(field.frame) == width.doubleValue - 32);
        CHECK(NSWidth(button.frame) == NSWidth(field.frame) && NSMinX(button.frame) == 16);
        CHECK(NSHeight(field.frame) == 56 && NSMinY(field.frame) - NSMaxY(button.frame) == 8);
      } else {
        CGFloat input = resize ? [expected[width] doubleValue] : width.doubleValue - 140;
        CHECK(NSWidth(field.frame) == input && NSHeight(field.frame) == 32);
        CHECK(NSMinX(button.frame) == input + 24 && NSMaxX(button.frame) == width.doubleValue - 16);
        CHECK(NSMinY(button.frame) == NSMinY(field.frame));
      }
      CHECK([view hitTest:NSMakePoint(NSMidX(button.frame), NSMidY(button.frame))] == button);
      CHECK([view hitTest:NSMakePoint(NSMinX(button.frame)-4, NSMidY(button.frame))] != button);
      CHECK(field.currentEditor == editor && [editor.string isEqual:@"京"]);
      CHECK(NSEqualRanges(editor.selectedRange, NSMakeRange(0, 1)));
      CHECK([bindings isEqual:s.subscriptions]);
      printf("%s width=%g input=%g button=%g scale=%g\n", variant.UTF8String, width.doubleValue,
             NSWidth(field.frame), NSMinX(button.frame), s.window.backingScaleFactor);
    }
  }
  // Exercise undo immediately after the scroll variant's IME cancellation.
  verifyShortcuts(s, field);
  verifyComposition(s, field);
  [button performClick:nil];
  [clear performClick:nil];
  [s flush];
  CHECK(!field.stringValue.length && [bindings isEqual:s.subscriptions]);
  CHECK([s.window makeFirstResponder:field]);
  editor = (id)field.currentEditor;
  CHECK(!editor.undoManager.canUndo && !editor.undoManager.canRedo);
  int beforeClose = actions;
  [editor setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0)
       replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(editor.hasMarkedText && actions == beforeClose);
  NSView *container = field.superview;
  NSScrollView *viewport = container.enclosingScrollView;
  [s.window performClose:nil];
  if (viewport || [variant isEqual:@"clip"])
    CHECK(!viewport.superview && !container.window);
  CHECK(actions == beforeClose && !field.stringValue.length && !field.currentEditor);
  CHECK(!field.delegate && !field.superview && !editor.string.length);
  CHECK(s.closing && !s.parts.count && !s.subscriptions.count && !s.window.visible);
  puts("PASS CSS");
}

// Let NSApplication dispatch window activation events before starting
// any edits. A nested NSRunLoop alone does not deliver key-window changes.
static void whenReady(int remaining) {
  NXApplication *app = (id)NSApp.delegate;
  NSWindow *window = app.screens.firstObject.window;
  if (window.isKeyWindow && NSApp.active) {
    verify();
    return;
  }
  CHECK(remaining > 0);
  if (remaining % 10 == 0) {
    [window makeKeyAndOrderFront:nil];
    [NSApp activate];
  }
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{ whenReady(remaining - 1); });
}

@interface CSSLaunch : NSObject
@end
@implementation CSSLaunch
+ (void)load {
  @autoreleasepool {
    [NSNotificationCenter.defaultCenter
      addObserverForName:NSApplicationDidFinishLaunchingNotification object:nil queue:nil
      usingBlock:^(NSNotification *note) {
        (void)note;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        [NSApp activateIgnoringOtherApps:YES];
#pragma clang diagnostic pop
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 300 * NSEC_PER_MSEC),
                       dispatch_get_main_queue(), ^{ whenReady(50); });
      }];
  }
}
@end
