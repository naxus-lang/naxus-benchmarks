// Observe the unmodified compiler output in a window that is never ordered
// on screen. Use the SDK's render, input, layout, paint and teardown paths.
#define ui_run split_interactive_run
#import "naxus_desktop.m"
#undef ui_run
@import IOSurface;
#include "../desktop-city/check.h"
#include "../desktop-city/geometry.h"
#include "../desktop-focus/split.h"

@interface SplitWindow : NSWindow
@property CGFloat testScale;
@end
@implementation SplitWindow
- (CGFloat)backingScaleFactor {
  return self.testScale ?: super.backingScaleFactor;
}
@end

static NXPart *findPart(NXScreen *s, NSControl *control) {
  for (NXPart *part in s.parts.allValues)
    if (part.control == control)
      return part;
  return nil;
}

static void pixels(NXScreen *s, NXPart *button, int scale) {
  NXMacGraphics *graphics = s.canvas.graphics;
  CHECK(s.canvas.stage == 4 && button.customPaint && button.control.layer.mask);
  CHECK(graphics.submitted && graphics.submitted == graphics.completed);
  IOSurfaceRef image = (__bridge IOSurfaceRef)graphics.layer.contents;
  NSSize size = s.window.contentView.bounds.size;
  CHECK(image && IOSurfaceGetWidth(image) == size.width * scale);
  CHECK(IOSurfaceGetHeight(image) == size.height * scale);
  CHECK(!IOSurfaceLock(image, kIOSurfaceLockReadOnly, NULL));
  NXBox b = button.layout.visible;
  int blue = 0;
  for (int y = 0; y < size.height * scale; ++y) {
    const uint32_t *row = (const uint32_t *)((const char *)IOSurfaceGetBaseAddress(image)
                                            + y * IOSurfaceGetBytesPerRow(image));
    for (int x = 0; x < size.width * scale; ++x) {
      if (row[x] != 0xff2563eb)
        continue;
      CHECK(x >= b.x * scale && x < (b.x + b.width) * scale);
      CHECK(y >= b.y * scale && y < (b.y + b.height) * scale);
      blue++;
    }
  }
  CHECK(!IOSurfaceUnlock(image, kIOSurfaceLockReadOnly, NULL));
  CHECK(b.width ? blue > b.width * b.height * scale * scale / 3 : !blue);
}

static void verify(NXScreen *s, BOOL custom) {
  NSArray<NSControl *> *order = [s.focusOrder copy];
  focusRing(s, order);
  NXPart *query = findPart(s, order[0]), *button = findPart(s, order[1]);
  NXPart *left = findPart(s, order[2]), *right = findPart(s, order[3]);
  CHECK(query.kind == 4 && button.kind == 5 && [button.text isEqual:@"クリア"]);
  CHECK([left.text isEqual:@"左"] && [right.text isEqual:@"右"]);
  CHECK([query.control isKindOfClass:custom ? NXLineInput.class : NXInput.class]);
  CHECK([button.control isKindOfClass:custom ? NXActionView.class : NXButton.class]);
  NXPart *longRow = nil, *shortRow = nil;
  for (NXPart *p in s.parts.allValues) {
    if (p.kind == 6 && [p.text hasSuffix:@".txt"]) longRow = p;
    if (p.kind == 6 && [p.text isEqual:@"main.nx"]) shortRow = p;
  }
  CHECK(shortRow && longRow && shortRow.layout.frame.y < longRow.layout.frame.y);
  editField(s, left.control, @"左だけ編集");
  editField(s, right.control, @"右だけ編集");
  id responder = focusField(s, left.control);
  CGFloat wide = 0;
  for (int scale = 1; scale <= 2; scale++) {
    ((SplitWindow *)s.window).testScale = scale;
    [s windowDidChangeBackingProperties:[NSNotification
        notificationWithName:NSWindowDidChangeBackingPropertiesNotification object:s.window]];
    for (int step = 0; step < 6; step++) {
      CGFloat width = (CGFloat[]){800, 320, 224, 128, 320, 800}[step];
      CGFloat height = step == 4 ? 54 : 600;
      [s.window setContentSize:NSMakeSize(width, height)];
      [s place];
      CHECK(!s.window.visible && !s.failed && s.window.backingScaleFactor == scale);
      CHECK(NSEqualSizes(s.window.contentView.bounds.size, NSMakeSize(width, height)));
      geometry(s);
      focusRing(s, order);
      CHECK(s.window.firstResponder == responder);
      CHECK([left.text isEqual:@"左だけ編集"] && [right.text isEqual:@"右だけ編集"]);
      CHECK(s.parts[longRow.key] == longRow && longRow.customPaint == custom);
      NXBox a = left.layout.frame, b = right.layout.frame;
      CHECK(a.y == b.y && a.y > longRow.layout.frame.y);
      CHECK(a.x == 8 && b.x == a.x + a.width + 8);
      CHECK(a.width == b.width && a.height == 32 && b.height == 32);
      CHECK(a.width == (width >= 264 ? (width - 24) / 2 : 120));
      CHECK(query.layout.frame.width == MAX(60, width - 160));
      if (step == 0) wide = longRow.layout.frame.height;
      if (step == 1) CHECK(longRow.layout.frame.height > wide);
      if (step == 2) CHECK(right.layout.visible.width == 88);
      if (step == 3) CHECK(!right.layout.visible.width);
      if (step == 4) CHECK(!left.layout.visible.height && !shortRow.layout.visible.height);
      if (step == 5) CHECK(longRow.layout.frame.height == wide && right.layout.visible.width == b.width);
      if (custom) pixels(s, button, scale);
      printf("scale=%d size=%gx%g row=%g top=%g pane=%g visible=%g,%g\n", scale, width,
             height, longRow.layout.frame.height, a.y, a.width, left.layout.visible.width,
             right.layout.visible.width);
    }
  }
  filterFiles(s, order, longRow);
  [s send:NXClose part:nil value:nil];
  CHECK(s.closing && !s.failed && !s.parts.count && !s.elements.count && !s.focusOrder);
  for (NSControl *c in order)
    CHECK(!c.superview && !c.window);
}

int ui_run(NXEntry entry) {
  @autoreleasepool {
    [NSApplication sharedApplication];
    NXScreen *s = [NXScreen new];
    s.entry = entry;
    s.parts = [NSMutableDictionary new];
    s.queue = [NSMutableArray new];
    s.window = [[SplitWindow alloc] initWithContentRect:NSMakeRect(0, 0, 800, 600)
        styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskResizable
        backing:NSBackingStoreBuffered defer:NO];
    s.window.releasedWhenClosed = NO;
    s.window.contentView.clipsToBounds = YES;
    s.window.autorecalculatesKeyViewLoop = NO;
    s.window.delegate = s;
    BOOL custom = [NSProcessInfo.processInfo.environment[@"NX_UI_PAINT_STAGE"] isEqual:@"4"];
    if (custom) {
      s.canvas = [NXCanvas new];
      s.canvas.stage = 4;
      s.canvas.graphics = [NXMacGraphics new];
      CHECK(s.canvas.graphics);
      s.window.contentView.wantsLayer = YES;
      [s.window.contentView.layer insertSublayer:s.canvas.graphics.layer atIndex:0];
    }
    [s send:NXMount part:nil value:nil];
    [s send:NXRender part:nil value:nil];
    CHECK(!s.failed && !s.window.visible);
    verify(s, custom);
    puts("PASS split");
    return 0;
  }
}
