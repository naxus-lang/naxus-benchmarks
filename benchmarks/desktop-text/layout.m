#import "layout.h"

id interval(NSRange r) {
  return r.location == NSNotFound ? NSNull.null : @[ @(r.location), @(r.length) ];
}

NSArray *rectValues(NSRect r) {
  return @[ @(r.origin.x), @(r.origin.y), @(r.size.width), @(r.size.height) ];
}

NSDictionary *coordinates(NSTextView *v, NSRect screen) {
  NSRect win = [v.window convertRectFromScreen:screen];
  NSRect local = [v convertRect:win fromView:nil];
  NSUInteger hit = [v characterIndexForInsertionAtPoint:NSMakePoint(NSMinX(local), NSMidY(local))];
  return @{
    @"screen" : rectValues(screen),
    @"window" : rectValues(win),
    @"view" : rectValues(local),
    @"origin" : rectValues([v.window convertRectToScreen:NSZeroRect]),
    @"viewport" : rectValues(v.visibleRect),
    @"hit" : @(hit)
  };
}

NSArray *lines(NSTextView *v) {
  NSLayoutManager *lm = v.layoutManager;
  [lm ensureLayoutForTextContainer:v.textContainer];
  NSPoint origin = v.textContainerOrigin;
  NSMutableArray *rows = [NSMutableArray array];
  void (^collect)(NSRect, NSRect, NSTextContainer *, NSRange, BOOL *) =
      ^(NSRect rect, NSRect used, NSTextContainer *container, NSRange glyphs, BOOL *stop) {
        (void)container;
        (void)stop;
        NSRange r = [lm characterRangeForGlyphRange:glyphs actualGlyphRange:NULL];
        // Only the two short fixed inputs enter this routine.
        if (v.string.length > 128)
          abort();
        CGFloat xs[129];
        NSUInteger indexes[129];
        NSUInteger count = [lm getLineFragmentInsertionPointsForCharacterAtIndex:r.location
                                                              alternatePositions:NO
                                                                  inDisplayOrder:NO
                                                                       positions:xs
                                                                characterIndexes:indexes];
        NSMutableArray *points = [NSMutableArray array];
        for (NSUInteger j = 0; j < count; j++) {
          CGFloat x = origin.x + NSMinX(rect) + xs[j];
          NSPoint p = NSMakePoint(x, origin.y + NSMidY(rect));
          [points addObject:@[ @(indexes[j]), @(x), @([v characterIndexForInsertionAtPoint:p]) ]];
        }
        [rows addObject:@{
          @"range" : interval(r),
          @"text" : [v.string substringWithRange:r],
          @"used" : rectValues(NSOffsetRect(used, origin.x, origin.y)),
          @"points" : points
        }];
      };
  [lm enumerateLineFragmentsForGlyphRange:[lm glyphRangeForTextContainer:v.textContainer]
                               usingBlock:collect];
  return rows;
}

NSArray *selectionRects(NSTextView *v) {
  NSPoint origin = v.textContainerOrigin;
  NSMutableArray *rects = [NSMutableArray array];
  NSRange glyphs = [v.layoutManager glyphRangeForCharacterRange:v.selectedRange
                                           actualCharacterRange:NULL];
  void (^collect)(NSRect, BOOL *) = ^(NSRect rect, BOOL *stop) {
    (void)stop;
    [rects addObject:rectValues(NSOffsetRect(rect, origin.x, origin.y))];
  };
  [v.layoutManager enumerateEnclosingRectsForGlyphRange:glyphs
                               withinSelectedGlyphRange:glyphs
                                        inTextContainer:v.textContainer
                                             usingBlock:collect];
  return rects;
}
