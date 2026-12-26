@import IOSurface;

static int expectedStage(void) {
  const char *stage = getenv("NX_UI_PAINT_STAGE");
  return stage ? atoi(stage) : 0;
}

// Compare the actual composited bands to a fresh, unpartitioned bitmap.
// Check ink separately so a blank reference cannot pass.
static void pixels(NXScreen *s) {
  NXMacGraphics *g = s.canvas.graphics;
  if (!expectedStage()) {
    CHECK(!g);
    return;
  }
  CHECK(g && g.submitted && g.submitted == g.completed);
  CHECK(g.layer.superlayer == s.window.contentView.layer);
  IOSurfaceRef image = (__bridge IOSurfaceRef)g.layer.contents;
  int scale = s.window.backingScaleFactor;
  int w = s.window.contentView.bounds.size.width * scale;
  int h = s.window.contentView.bounds.size.height * scale;
  CHECK(image && IOSurfaceGetWidth(image) == (size_t)w &&
        IOSurfaceGetHeight(image) == (size_t)h && g.layer.contentsScale == scale);
  CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CGContextRef full = CGBitmapContextCreate(NULL, w, h, 8, w * 4, space,
      kCGBitmapByteOrder32Little | kCGImageAlphaPremultipliedFirst);
  CGColorSpaceRelease(space);
  CGContextTranslateCTM(full, 0, h);
  CGContextScaleCTM(full, scale, -scale);
  [NSGraphicsContext saveGraphicsState];
  NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithCGContext:full flipped:YES];
  for (NXPaint *p in displayList(s.root, expectedStage(), ^NXButtonState *(NXElement *e) {
    return ((NXPart *)e).buttonState;
  }))
    rasterCommand(p);
  [NSGraphicsContext restoreGraphicsState];
  CHECK(!IOSurfaceLock(image, kIOSurfaceLockReadOnly, NULL));
  for (int y = 0; y < h; ++y)
    CHECK(!memcmp((char *)IOSurfaceGetBaseAddress(image) + y * IOSurfaceGetBytesPerRow(image),
                  (char *)CGBitmapContextGetData(full) + y * w * 4, w * 4));
  CHECK(!IOSurfaceUnlock(image, kIOSurfaceLockReadOnly, NULL));
  uint32_t *data = CGBitmapContextGetData(full);
  CHECK(data[0] == 0xfff5f5f7);
  for (NXPart *p in s.parts.allValues) {
    if (!p.control)
      continue;
    BOOL custom = p.kind != 4 && (p.kind != 5 || expectedStage() >= 3) &&
                  (p.kind != 6 || expectedStage() >= 2);
    CHECK(p.customPaint == custom && !!p.control.layer.mask == custom);
    NXBox b = p.layout.visible;
    if (b.height < 20)
      continue;
    // Sample the two border widths independently of the command list.
    if (p.buttonState && b.width > 10 && b.y == p.layout.frame.y) {
      int edge = (int)(b.y * scale) * w + (int)((b.x + 5) * scale);
      if (p.buttonState.focused) {
        CHECK(data[edge] == 0xff0066db && data[edge + w * scale] == 0xff0066db);
      } else if (p.buttonState.hovered) {
        CHECK(data[edge] == 0xff363640);
      }
      if (p.buttonState.pressed)
        CHECK(data[edge + 3 * w * scale] == 0xffbdbdbd);
    }
    int ink = 0;
    for (int y = (b.y + 2) * scale; y < (b.y + b.height - 2) * scale; y++)
      for (int x = (b.x + 2) * scale; x < (b.x + b.width - 2) * scale; x++)
        ink += (data[y * w + x] & 255) < 160;
    CHECK(custom ? ink > 0 : ink == 0);
  }
  CGContextRelease(full);
}

static void longList(NXScreen *s, int slot, NSArray *old) {
  if (expectedStage() != 3)
    return;
  NSMutableArray *many = [NSMutableArray new];
  for (int i = 0; i < 1000; ++i)
    [many addObject:@[@(100 + i), [NSString stringWithFormat:@"都市 City %d", i]]];
  ui_set(s, slot, many);
  [s send:NXRender part:nil value:nil];
  NXMacGraphics *g = s.canvas.graphics;
  NXPart *last = parts(s, 6).lastObject;
  CHECK(parts(s, 6).count == 1000 && !last.layout.visible.height);
  pixels(s);
  [s repaint];
  CHECK(!g.updated && g.reused == 15);
  int visible = 0;
  for (NXPart *p in parts(s, 6))
    visible += p.layout.visible.height > 0;
  int commands = 0;
  for (NXPaint *p in displayList(s.root, expectedStage(), ^NXButtonState *(NXElement *e) { (void)e; return nil; }))
    commands += [p.text hasPrefix:@"都市 City"];
  CHECK(commands == visible && visible > 0 && visible < 15);
  many[0] = @[@100, @"変更後"];
  ui_set(s, slot, [many copy]);
  [s send:NXRender part:nil value:nil];
  CHECK(g.updated > 0 && g.updated <= 2 && g.reused + g.updated == 15);
  printf("1000 rows visible=%d updated=%d reused=%d\n", visible, g.updated, g.reused);
  pixels(s);
  NXPart *first = parts(s, 6).firstObject;
  [s.window setContentSize:NSMakeSize(460, first.layout.frame.y + 8)];
  CHECK(first.layout.visible.height == 8);
  pixels(s);
  [s.window setContentSize:NSMakeSize(460, 460)];
  CHECK(parts(s, 6).firstObject == first && parts(s, 6).lastObject == last);
  pixels(s);
  ui_set(s, slot, old);
  [s send:NXRender part:nil value:nil];
  CHECK(!first.parent && !last.parent && !last.control.superview && !s.elements[last.key]);
  pixels(s);
}
