@import IOSurface;
// Read back the presented BGRA surface, independently of the hit test.
static void checkPixels(NXLineInput *e, NSRect selection) {
  IOSurfaceRef surface = (__bridge IOSurfaceRef)e.row.image.contents;
  CGFloat scale = e.row.image.contentsScale;
  CHECK(IOSurfaceLock(surface, kIOSurfaceLockReadOnly, NULL) == 0);
  size_t stride = IOSurfaceGetBytesPerRow(surface);
  int width = (int)IOSurfaceGetWidth(surface),
      height = (int)IOSurfaceGetHeight(surface);
  int first = width, last = -1, ink = 0;
  for (int y = 0; y < height; ++y) {
    const uint8_t *pixels =
        (uint8_t *)IOSurfaceGetBaseAddress(surface) + stride * y;
    for (int x = 0; x < width; x++) {
      const uint8_t *color = pixels + x * 4;
      if (color[2] < 80)
        ink++;
      if (color[0] > 245 && color[2] < 190 && color[2] > 150) {
        first = MIN(first, x);
        last = MAX(last, x);
      }
    }
  }
  CHECK(IOSurfaceUnlock(surface, kIOSurfaceLockReadOnly, NULL) == 0);
  CHECK(ink > 10 && last > first);
  CHECK(fabs(first - (NSMinX(selection) - NXLinePad) * scale) <= 1);
  CHECK(fabs(last + 1 - (NSMaxX(selection) - NXLinePad) * scale) <= 1);
  printf("selection pixels [%d,%d) ink=%d\n", first, last + 1, ink);
}
static void key(NXLineInput *e, NSString *key, int code) {
  NSEventModifierFlags flags = NSEventModifierFlagCommand;
  if ([key isEqual:@"Z"])
    flags |= NSEventModifierFlagShift;
  NSEvent *event = [NSEvent keyEventWithType:NSEventTypeKeyDown
                                    location:NSZeroPoint
                               modifierFlags:flags
                                   timestamp:0
                                windowNumber:e.window.windowNumber
                                     context:nil
                                  characters:key
                 charactersIgnoringModifiers:key
                                   isARepeat:NO
                                     keyCode:code];
  NSMenu *menu = [NSApp.mainMenu itemWithTitle:@"編集"].submenu;
  [menu update];
  CHECK(e.window.isKeyWindow && e.window.firstResponder == e);
  CHECK([menu performKeyEquivalent:event]);
}
static void point(NXLineInput *e, NSUInteger i, BOOL drag) {
  NSRange actual;
  NSRect screen = [e firstRectForCharacterRange:NSMakeRange(i, 0)
                                    actualRange:&actual];
  CHECK(actual.location == i && [e characterIndexForPoint:screen.origin] == i);
  NSPoint p = [e.window convertPointFromScreen:screen.origin];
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
static void checkEditor(NXScreen *s, NXLineInput *e) {
  CHECK(e.row && e.row.image.contents && e.font.pointSize == 16);
  int before = actions;
  e.clipboard = [NSPasteboard pasteboardWithUniqueName];
  key(e, @"a", 0);
  key(e, @"c", 8);
  CHECK([[e.clipboard stringForType:NSPasteboardTypeString] isEqual:@"京"]);
  key(e, @"x", 7);
  [s flush];
  CHECK(!e.stringValue.length && actions == before + 1);
  key(e, @"z", 6);
  [s flush];
  CHECK([e.stringValue isEqual:@"京"] && actions == before + 2);
  key(e, @"Z", 6);
  [s flush];
  CHECK(!e.stringValue.length && actions == before + 3);
  key(e, @"v", 9);
  [s flush];
  CHECK([e.stringValue isEqual:@"京"] && actions == before + 4);
  [part(s, 5, @"検索条件をクリア").control performClick:nil];
  [s flush];
  [e undo:nil];
  CHECK(!e.stringValue.length && actions == before + 5 &&
        !e.row.buffer.past.count);
  [part(s, 5, @"京で検索").control performClick:nil];
  [s flush];
  CHECK(e.selectedRange.length == 1 && actions == before + 6);
  [e moveToEndOfLine:nil];
  NSString *left = @"\uF702";
  [s.window
      sendEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown
                                       location:NSZeroPoint
                                  modifierFlags:NSEventModifierFlagShift |
                                                NSEventModifierFlagFunction |
                                                NSEventModifierFlagNumericPad
                                      timestamp:0
                                   windowNumber:s.window.windowNumber
                                        context:nil
                                     characters:left
                    charactersIgnoringModifiers:left
                                      isARepeat:NO
                                        keyCode:123]];
  CHECK(NSEqualRanges(e.selectedRange, NSMakeRange(0, 1)));
  mark(e, @"おおさか");
  [e doCommandBySelector:@selector(cancelOperation:)];
  [s flush];
  CHECK([e.stringValue isEqual:@"京"] && !e.hasMarkedText &&
        e.row.buffer.anchor == 1 && e.row.buffer.cursor == 0 &&
        !e.row.buffer.past.count && actions == before + 6 &&
        part(s, 2, @"検索結果 2 件"));
  // An explicit cancellation restores the selection. A single-line
  // client can also receive a replacement with an empty string.
  mark(e, @"おおさか");
  mark(e, @"");
  [s flush];
  CHECK(!e.stringValue.length && actions == before + 7 &&
        part(s, 2, @"検索結果 3 件"));
  [e undo:nil];
  [s flush];
  CHECK([e.stringValue isEqual:@"京"] && e.selectedRange.length == 1 &&
        actions == before + 8);
  NSString *mixed = @"東京 Tokyo から大阪 Osaka へ移動します。";
  [e insertText:mixed replacementRange:implicit];
  [s flush];
  before = actions;
  [e moveToBeginningOfLine:nil];
  NSUInteger built = e.row.graphics.submitted;
  for (NSUInteger i = 0; i <= 8; i++) {
    point(e, i, NO);
    CHECK(e.selectedRange.location == i);
  }
  CHECK(e.row.graphics.submitted == built);
  point(e, 3, NO);
  point(e, 8, YES);
  CHECK([[e.stringValue substringWithRange:e.selectedRange] isEqual:@"Tokyo"]);
  NSRect selection = [e firstRectForCharacterRange:e.selectedRange
                                       actualRange:NULL];
  CHECK(fabs(selection.size.width - ([e.row x:8] - [e.row x:3])) < 0.01);
  NSRect localSelection = [e convertRect:[e.window convertRectFromScreen:selection]
                                fromView:nil];
  for (int scale = 1; scale <= 2; ++scale) {
    [e.row show:e.bounds.size scale:scale focus:YES];
    CHECK(!e.row.fallback && e.row.image.contentsScale == scale);
    checkPixels(e, localSelection);
    CHECK([e characterIndexForPoint:selection.origin] == e.selectedRange.location);
  }
  [e refresh];
  [e insertText:@"大阪" replacementRange:implicit];
  [s flush];
  CHECK([e.stringValue hasPrefix:@"東京 大阪"] && actions == before + 1);
  [e undo:nil];
  [s flush];
  CHECK([e.stringValue isEqual:mixed] &&
        NSEqualRanges(e.selectedRange, NSMakeRange(3, 5)));
  [e selectAll:nil];
  [e insertText:[mixed stringByAppendingString:mixed]
      replacementRange:implicit];
  [s flush];
  CHECK(e.row.buffer.scroll > 0);
  before = actions;
  mark(e, @"おおさか");
  NSInteger writes = e.clipboard.changeCount;
  [e doCommandBySelector:@selector(insertTab:)];
  [e undo:nil];
  [e cut:nil];
  CHECK(e.clipboard.changeCount == writes);
  [e.clipboard releaseGlobally];
  e.clipboard = nil;
  CHECK(e.hasMarkedText && e.window.firstResponder == e && actions == before);
  for (int width = 360; width <= 560; width += 200) {
    [s.window setContentSize:NSMakeSize(width, 460)];
    NSRange actual;
    NSRect r = [e firstRectForCharacterRange:e.markedRange actualRange:&actual];
    CHECK(NSEqualRanges(actual, e.markedRange) &&
          [e characterIndexForPoint:r.origin] == actual.location);
    NSRect local = [e convertRect:[s.window convertRectFromScreen:r]
                         fromView:nil];
    CHECK(NSContainsRect(e.bounds, local));
    CHECK(fabs(NSMinX(local) -
               (NXLinePad + [e.row x:actual.location] - e.row.buffer.scroll)) < 0.01);
    printf("candidate scale=%.1f scroll=%.1f x=%.1f width=%.1f\n",
           s.window.backingScaleFactor, e.row.buffer.scroll, local.origin.x,
           local.size.width);
  }
  mark(e, @"");
  CHECK(actions == before);
  [e moveToBeginningOfLine:nil];
  CHECK(e.row.buffer.scroll == 0 && actions == before);
  // A failed submission must not cover the new text with an old surface.
  [e.row.graphics stop];
  mark(e, @"あ");
  CHECK(e.row.fallback && e.row.image.hidden && e.hasMarkedText);
  [e displayIfNeeded];
  NSRect candidate = [e firstRectForCharacterRange:e.markedRange actualRange:NULL];
  CHECK([e characterIndexForPoint:candidate.origin] == 0);
  mark(e, @"");
  CHECK(!e.hasMarkedText && actions == before);
  puts("PASS geometry, selection, IME, scroll, menu actions, history");
}
