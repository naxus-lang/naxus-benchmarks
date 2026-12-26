// Invoke AppKit hit testing in window coordinates on a non-frontmost window.
- (void)checkFrames {
  NSArray *controls =
      @[ group, east, west, language, divider, tabs, hint, notes, list ];
  for (NSView *v in controls) {
    if (v.hidden)
      continue;
    CHECK(NSContainsRect(self.bounds, v.frame));
    for (NSView *other in controls)
      if (v != other && !other.hidden)
        CHECK(!NSIntersectsRect(v.frame, other.frame));
    NSPoint center =
        [self convertPoint:NSMakePoint(NSMidX(v.frame), NSMidY(v.frame))
                    toView:nil];
    NSView *hit = [self hitTest:center];
    CHECK(hit == v || [hit isDescendantOf:v]);
    if ([v isKindOfClass:NSButton.class])
      CHECK(v.fittingSize.width <= NSWidth(v.frame));
  }
  CHECK(tabs.fittingSize.width <= NSWidth(tabs.frame));
  CHECK(NSWidth(list.frame) >= m.detail && NSWidth(group.frame) >= m.sidebar);
  CHECK(
      [hint.cell cellSizeForBounds:NSMakeRect(0, 0, NSWidth(hint.frame), 1000)]
          .height <= NSHeight(hint.frame));
  CHECK(self.window.firstResponder == editor);
}
- (NSEvent *)mouse:(NSEventType)type at:(NSPoint)p {
  return [NSEvent mouseEventWithType:type
                            location:p
                       modifierFlags:0
                           timestamp:0
                        windowNumber:self.window.windowNumber
                             context:nil
                         eventNumber:1
                          clickCount:1
                            pressure:1];
}
- (void)scroll:(NSInteger)y {
  NSInteger a = rows.first, b = rows.end, before = rows.generated;
  [list.contentView scrollToPoint:NSMakePoint(0, y)];
  [list reflectScrolledClipView:list.contentView];
  NSRect visible = rows.visibleRect;
  CHECK(NSMinY(visible) == y);
  NSInteger first = y / RowHeight, end = ceil(NSMaxY(visible) / RowHeight);
  NSInteger reused = MAX(0, MIN(b, end) - MAX(a, first));
  CHECK(rows.first == first && rows.end == end);
  CHECK(rows.generated - before == end - first - reused);
  CHECK(end - first <= ceil(NSHeight(visible) / RowHeight) + 1);
  printf("N=%ld y=%ld [%ld,%ld) composited=%ld built=%ld reused=%ld\n",
         rows.count, y, first, end, end - first, rows.generated - before,
         reused);
  if (a != first || b != end)
    for (NSNumber *key in rows.updates) {
      NSInteger k = key.integerValue;
      CHECK(k >= first && k < end && (k < a || k >= b));
    }
}
- (void)exercise {
  NSRange implicit = NSMakeRange(NSNotFound, 0);
  editor.selectedRange = NSMakeRange(0, 2);
  NSString *original = editor.string.copy;
  [editor setMarkedText:@"とうきょう"
          selectedRange:NSMakeRange(5, 0)
       replacementRange:implicit];
  [self split:260];
  CHECK(editor.hasMarkedText);
  [editor insertText:@"東京" replacementRange:implicit];
  CHECK(!editor.hasMarkedText && [editor.string isEqual:original]);
  editor.selectedRange = NSMakeRange(0, 0);
  [editor setMarkedText:@"仮"
          selectedRange:NSMakeRange(1, 0)
       replacementRange:implicit];
  [editor insertText:@"" replacementRange:implicit];
  CHECK(!editor.hasMarkedText && [editor.string isEqual:original]);
  editor.selectedRange = NSMakeRange(3, 5);
  [group performClick:nil];
  CHECK(east.hidden && west.hidden);
  [group performClick:nil];
  CHECK(!east.hidden && !west.hidden);
  [west performClick:nil];
  CHECK(osaka);
  [self split:224];
  CGFloat tall = 0, shortest = 1000;
  for (NSNumber *width in @[ @800, @(m.minimum), @1120, @800 ]) {
    [self.window setContentSize:NSMakeSize(width.doubleValue, 540)];
    CHECK(NSWidth(self.bounds) == width.doubleValue);
    CHECK(NSMinX(divider.frame) == [self limit:224]);
    for (int lang = 0; lang < 2; lang++) {
      CHECK(english == lang);
      for (NSNumber *x in @[ @0, @2000, @224 ]) {
        NSPoint dest =
            [self convertPoint:NSMakePoint(x.doubleValue + m.handle / 2, 100)
                        toView:nil];
        [divider mouseDragged:[self mouse:NSEventTypeLeftMouseDragged at:dest]];
        CHECK(NSMinX(divider.frame) == [self limit:x.doubleValue]);
        [self checkFrames];
        tall = MAX(tall, NSHeight(hint.frame));
        shortest = MIN(shortest, NSHeight(hint.frame));
        CHECK(osaka && [editor.string isEqual:original] &&
              NSEqualRanges(editor.selectedRange, NSMakeRange(3, 5)));
      }
      [language performClick:nil];
    }
    printf("width=%.0f ja/en split min/max/restore OK\n", NSWidth(self.bounds));
  }
  CHECK(tall > shortest);
  [east performClick:nil];
  CHECK(!osaka);
  for (int tab = 0; tab < 2; tab++) {
    tabs.selectedSegment = tab;
    [tabs sendAction:tabs.action to:tabs.target];
    CHECK(rows.count == (tab ? m.large : m.small));
    NSInteger middle = rows.count / 2 * RowHeight + 7,
              last = NSHeight(rows.frame) - NSHeight(rows.visibleRect);
    [self scroll:0];
    [self scroll:RowHeight];
    [self scroll:middle];
    [self scroll:middle + RowHeight];
    [self scroll:middle];
    [self scroll:last];
    CHECK(rows.end == rows.count);
    NSPoint p = [rows convertPoint:NSMakePoint(24, NSHeight(rows.frame) - 12)
                            toView:nil];
    CHECK([self hitTest:p] == rows);
    [rows mouseDown:[self mouse:NSEventTypeLeftMouseDown at:p]];
    CHECK(rows.selected == rows.count - 1 && rows.built == 1 &&
          [rows.updates.firstObject integerValue] == rows.selected);
    [language performClick:nil];
    CHECK(rows.selected == rows.count - 1);
    [language performClick:nil];
    [self scroll:last - RowHeight];
    [self scroll:0];
  }
  [self.window setContentSize:self.window.contentMinSize];
  [self checkFrames];
}
