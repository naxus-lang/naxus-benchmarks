// AppKit's actual view, hit testing and screen coordinates are the oracle.
// Do not use the adapter's conversion routines to construct expectations.
static NSRect windowBox(NXBox b, NSView *root) {
  if (!b.width || !b.height)
    return NSZeroRect;
  NSRect rect = NSMakeRect(b.x, NSMaxY(root.bounds) - b.y - b.height, b.width, b.height);
  return [root convertRect:rect toView:nil];
}

static void sameRect(NSRect expected, NSRect actual, NXPart *p, const char *source) {
  if (NSIsEmptyRect(expected) && NSIsEmptyRect(actual))
    return;
  if (fabs(NSMinX(expected) - NSMinX(actual)) > 0.001 ||
      fabs(NSMinY(expected) - NSMinY(actual)) > 0.001 ||
      fabs(NSWidth(expected) - NSWidth(actual)) > 0.001 ||
      fabs(NSHeight(expected) - NSHeight(actual)) > 0.001) {
    fprintf(stderr, "%s (%s): expected %s, got %s\n", source, p.text.UTF8String,
            NSStringFromRect(expected).UTF8String, NSStringFromRect(actual).UTF8String);
    exit(1);
  }
}

static BOOL hitsPart(NSView *root, NSControl *control, NSPoint point) {
  NSView *hit = [root hitTest:[root.superview convertPoint:point fromView:nil]];
  return hit && (hit == control || [hit isDescendantOf:control] || hit == control.currentEditor);
}

static void geometry(NXScreen *screen) {
  NSView *root = screen.window.contentView;
  NSRect bounds = [root convertRect:root.bounds toView:nil];
  for (NXPart *p in screen.parts.allValues) {
    NSControl *c = p.control;
    if (!c)
      continue;
    NXLayout layout = p.layout;
    NSRect frame = [c convertRect:c.bounds toView:nil];
    NSRect clip = bounds;
    if (c.superview != root) {
      NSView *port = c.enclosingScrollView.contentView ?: c.superview;
      clip = NSIntersectionRect(clip, [port convertRect:port.bounds toView:nil]);
    }
    NSRect visible = NSIntersectionRect(frame, clip);
    sameRect(frame, windowBox(layout.frame, root), p, "frame");
    sameRect(clip, windowBox(layout.clip, root), p, "clip");
    sameRect(visible, windowBox(layout.visible, root), p, "visible");
    sameRect(visible, [c convertRect:NSIntersectionRect(c.bounds, c.visibleRect) toView:nil],
             p, "AppKit visibleRect");
    NSRect expected = NSIsEmptyRect(visible) ? NSZeroRect :
        [screen.window convertRectToScreen:visible];
    sameRect(expected, c.accessibilityFrame, p, "accessibilityFrame");
    if (!NSIsEmptyRect(visible)) {
      NSPoint center = NSMakePoint(NSMidX(visible), NSMidY(visible));
      id ax = [screen.window accessibilityHitTest:[screen.window convertPointToScreen:center]];
      CHECK(ax && (ax == c || ax == c.cell));
      sameRect(expected, [(id<NSAccessibility>)ax accessibilityFrame], p, "AX hit frame");
      if (!hitsPart(root, c, center)) {
        fprintf(stderr, "missed %s at %s\n", p.text.UTF8String, NSStringFromPoint(center).UTF8String);
        exit(1);
      }
    }
    for (int edge = 0; edge < 4; ++edge) {
      NSPoint point = NSMakePoint(NSMidX(frame), NSMidY(frame));
      if (edge < 2)
        point.y = edge ? NSMaxY(frame) - 1 : NSMinY(frame) + 1;
      else
        point.x = edge == 2 ? NSMaxX(frame) - 1 : NSMinX(frame) + 1;
      if (!NSPointInRect(point, visible)) {
        CHECK(!hitsPart(root, c, point));
        if (NSPointInRect(point, bounds)) {
          id ax = [screen.window accessibilityHitTest:[screen.window convertPointToScreen:point]];
          CHECK(ax != c && ax != c.cell);
        }
      }
    }
  }
}
