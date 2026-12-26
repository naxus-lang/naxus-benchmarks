#import "../desktop-city/check.h"
#import "naxus_desktop_multiline.h"
@import IOSurface;

@interface Recorder : NSObject
@property int changes;
@end
@implementation Recorder
- (void)changed:(id)sender {
  ++_changes;
}
@end

static NSRange implicit = {NSNotFound, 0};
static void mark(id<NSTextInputClient> e, NSString *text) {
  [e setMarkedText:text
         selectedRange:NSMakeRange(text.length, 0)
      replacementRange:implicit];
}
static NSRect candidate(NXMultilineInput *e, NSUInteger i) {
  NSRange actual;
  NSRect screen = [e firstRectForCharacterRange:NSMakeRange(i, 0)
                                    actualRange:&actual];
  CHECK(actual.location == i && !actual.length);
  CHECK([e characterIndexForPoint:screen.origin] == i);
  CHECK([e characterIndexForPoint:NSMakePoint(NSMinX(screen),
                                              NSMidY(screen))] == i);
  return [e convertRect:[e.window convertRectFromScreen:screen] fromView:nil];
}
static void point(NXMultilineInput *e, NSUInteger i, BOOL drag) {
  NSRect rect = candidate(e, i);
  NSPoint p = [e convertPoint:NSMakePoint(NSMinX(rect), NSMidY(rect))
                       toView:nil];
  NSEvent *event =
      [NSEvent mouseEventWithType:drag ? NSEventTypeLeftMouseDragged
                                       : NSEventTypeLeftMouseDown
                         location:p
                    modifierFlags:0
                        timestamp:0
                     windowNumber:e.window.windowNumber
                          context:nil
                      eventNumber:1
                       clickCount:1
                         pressure:1];
  if (drag)
    [e mouseDragged:event];
  else
    [e mouseDown:event];
}
static void pixels(NXMultilineInput *e) {
  for (int scale = 1; scale <= 2; ++scale) {
    [e.row show:e.bounds.size scale:scale focus:YES];
    IOSurfaceRef surface = (__bridge IOSurfaceRef)e.row.image.contents;
    CHECK(surface && !e.row.fallback && e.row.image.contentsScale == scale);
    CHECK(!IOSurfaceLock(surface, kIOSurfaceLockReadOnly, NULL));
    int blueRows = 0, ink = 0;
    for (size_t y = 0; y < IOSurfaceGetHeight(surface); y++) {
      const uint8_t *p = (uint8_t *)IOSurfaceGetBaseAddress(surface) +
                         y * IOSurfaceGetBytesPerRow(surface);
      BOOL blue = NO;
      for (size_t x = 0; x < IOSurfaceGetWidth(surface); x++, p += 4) {
        if (p[0] > 245 && p[2] > 150 && p[2] < 190)
          blue = YES;
        if (p[2] < 80)
          ink++;
      }
      blueRows += blue;
    }
    CHECK(!IOSurfaceUnlock(surface, kIOSurfaceLockReadOnly, NULL));
    CHECK(ink > 10 && blueRows >= 2 * scale * e.font.pointSize);
    printf("scale=%d blue rows=%d ink=%d\n", scale, blueRows, ink);
  }
  [e refresh];
}

static void compareEditors(NSWindow *window, NXMultilineInput *e) {
  NSTextView *standard = [[NSTextView alloc] initWithFrame:e.frame];
  standard.richText = NO;
  standard.allowsUndo = YES;
  standard.font = e.font;
  [window.contentView addSubview:standard];
  NSPasteboard *board = [NSPasteboard pasteboardWithUniqueName];
  e.clipboard = board;
  NSString *first = @"京都 Kyoto station and 東京 Tokyo";
  NSString *sample = [first stringByAppendingString:@"\n大阪 Osaka"];
  NSRange selection = NSMakeRange(3, first.length);
  for (id view in @[ standard, e ]) {
    CHECK([window makeFirstResponder:view]);
    [view insertText:first replacementRange:implicit];
    [view insertNewline:nil];
    [view insertText:@"大阪 Osaka" replacementRange:implicit];
    NSString * (^body)(void) = ^NSString * {
      return view == e ? e.stringValue : standard.string;
    };
    CHECK([body() isEqual:sample]);
    if (view == e) {
      point(e, NSMaxRange(selection), NO);
      point(e, selection.location, YES);
      pixels(e);
    } else
      standard.selectedRange = selection;
    for (NSNumber *width in @[ @115, @480 ]) {
      [view setFrameSize:NSMakeSize(width.doubleValue, 180)];
      CHECK([body() isEqual:sample] &&
            NSEqualRanges([view selectedRange], selection));
    }
    if (view == e)
      [e copy:nil];
    else
      CHECK([standard
          writeSelectionToPasteboard:board
                               types:standard.writablePasteboardTypes]);
    NSString *piece = [sample substringWithRange:selection];
    CHECK([[board stringForType:NSPasteboardTypeString] isEqual:piece]);
    if (view == e)
      [e cut:nil];
    else
      [standard deleteBackward:nil];
    CHECK([body() isEqual:[sample stringByReplacingCharactersInRange:selection
                                                          withString:@""]]);
    if (view == e)
      [e paste:nil];
    else
      CHECK([standard readSelectionFromPasteboard:board]);
    CHECK([body() isEqual:sample]);
    if (view == standard)
      [standard breakUndoCoalescing];
    // All synthetic events run in one turn. Isolate the standard undo group.
    if (view == standard)
      [standard.undoManager removeAllActions];
    mark(view, @"とう");
    CHECK([view hasMarkedText]);
    [view insertText:@"東京" replacementRange:implicit];
    NSString *committed = [sample
        stringByReplacingCharactersInRange:NSMakeRange(NSMaxRange(selection), 0)
                                withString:@"東京"];
    CHECK(![view hasMarkedText] && [body() isEqual:committed]);
    if (view == standard)
      [standard breakUndoCoalescing];
    CHECK([view tryToPerform:@selector(undo:) with:nil] &&
          [body() isEqual:sample]);
    CHECK([view tryToPerform:@selector(redo:) with:nil] &&
          [body() isEqual:committed]);
    [board clearContents];
    printf("PASS %s edits\n", view == e ? "custom" : "standard");
  }
  [standard removeFromSuperview];
  [board releaseGlobally];
  e.clipboard = nil;
}

static void exercise(NXMultilineInput *e, Recorder *rec) {
  NSString *text = @"旅 Kyoto and Tokyo 旅 Kyoto and Tokyo\n\n次の駅 Next\r\n";
  CHECK([e applyModel:text]);
  NXEditBuffer *b = e.row.buffer;
  [b move:40 extend:NO];
  [b move:2 extend:YES];
  [e refresh];
  int before = rec.changes;
  mark(e, @"に");
  mark(e, @"にほん");
  CHECK(![e applyModel:@"ignored"]);
  [e doCommandBySelector:@selector(cancelOperation:)];
  CHECK(!e.hasMarkedText && [e.stringValue isEqual:text] && b.cursor == 2 &&
        b.anchor == 40);
  CHECK(!b.past.count && rec.changes == before);
  mark(e, @"かな");
  mark(e, @"");
  CHECK([b.text isEqual:text] && rec.changes == before && !b.past.count);
  mark(e, @"かな");
  [e insertText:@"" replacementRange:implicit];
  CHECK([b.text isEqual:text] && b.cursor == 2 && b.anchor == 40 &&
        rec.changes == before && !b.past.count);
  [b move:26 extend:NO];
  mark(e, @"きょう");
  NSRect wide = candidate(e, b.cursor);
  [e setFrameSize:NSMakeSize(110, 180)];
  NSRect narrow = candidate(e, b.cursor);
  CHECK(NSMinY(narrow) < NSMinY(wide) && e.hasMarkedText);
  CHECK(NSEqualRects(narrow, e.row.caret.frame));
  NSRange actual;
  [e firstRectForCharacterRange:NSMakeRange(0, b.text.length)
                    actualRange:&actual];
  CHECK(actual.location == 0 && actual.length > 0 && actual.length < 26);
  [e insertText:@"今日" replacementRange:implicit];
  CHECK(rec.changes == before + 1 && b.past.count == 1);
  [e undo:nil];
  CHECK([b.text isEqual:text] && b.cursor == 26);
  [e redo:nil];
  CHECK([b.text containsString:@"今日"] && rec.changes == before + 3);
  CHECK([e applyModel:@"上\n\n下\r\n"]);
  [b move:0 extend:NO];
  [e moveDown:nil];
  CHECK(b.cursor == 2);
  [e moveDownAndModifySelection:nil];
  CHECK(b.cursor == 3 && b.anchor == 2);
  [e moveDown:nil];
  CHECK(b.cursor == b.text.length);
  [e moveUp:nil];
  CHECK(b.cursor == 3);
  [e setFrameSize:NSMakeSize(180, 80)];
  [e selectAll:nil];
  [e insertText:[@"" stringByPaddingToLength:300
                                  withString:@"日本語 ABC\n"
                             startingAtIndex:0]
      replacementRange:implicit];
  CHECK(b.scroll > 0);
  mark(e, @"おおさか");
  CGFloat end = b.scroll;
  CHECK(NSContainsRect(e.bounds, candidate(e, b.cursor)));
  CGEventRef wheel =
      CGEventCreateScrollWheelEvent(NULL, kCGScrollEventUnitPixel, 1, 2000);
  [e scrollWheel:[NSEvent eventWithCGEvent:wheel]];
  CFRelease(wheel);
  CHECK(b.scroll < end && e.row.caret.hidden);
  mark(e, @"大阪");
  CHECK(b.scroll > 0 && !e.row.caret.hidden &&
        NSContainsRect(e.bounds, candidate(e, b.cursor)));
  [e unmarkText];
  CHECK([b.text hasSuffix:@"大阪"]);
  [e.row.graphics stop];
  [e insertNewline:nil];
  CHECK(e.row.fallback && NSContainsRect(e.bounds, candidate(e, b.cursor)));
  puts("PASS composition, resize, fragments, CRLF, vertical motion, scroll and "
       "fallback");
}

int main(void) {
  @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp finishLaunching];
    NSWindow *w =
        [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 500, 200)
                                    styleMask:NSWindowStyleMaskTitled
                                      backing:NSBackingStoreBuffered
                                        defer:NO];
    w.releasedWhenClosed = NO;
    Recorder *rec = [Recorder new];
    NSHashTable *live = [NSHashTable weakObjectsHashTable];
    for (int i = 0; i < 15; i++)
      @autoreleasepool {
        NXMultilineInput *e =
            [[NXMultilineInput alloc] initWithFrame:NSMakeRect(0, 0, 480, 180)];
        e.target = rec;
        e.action = @selector(changed:);
        e.textColor = NSColor.blackColor;
        e.backgroundColor = NSColor.whiteColor;
        [live addObject:e];
        [w.contentView addSubview:e];
        CHECK([w makeFirstResponder:e]);
        if (!i) {
          compareEditors(w, e);
          exercise(e, rec);
        }
        mark(e, @"仮");
        int before = rec.changes;
        [e disconnectInput];
        [e removeFromSuperview];
        [e insertText:@"late" replacementRange:implicit];
        CHECK(!e.row && !e.stringValue.length && rec.changes == before);
      }
    [w close];
    printf("disconnected remaining=%lu\n",
           (unsigned long)live.allObjects.count);
    CHECK(!live.allObjects.count);
  }
  return 0;
}
