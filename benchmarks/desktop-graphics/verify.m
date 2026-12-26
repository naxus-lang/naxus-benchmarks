#import "surface.h"

static NSData *pixels(Painter *p, Step op, int scale) {
  [p prepare:op scale:scale sample:[Sample new]];
  int w = op.width * scale, h = op.height * scale;
  NSMutableData *out = [NSMutableData dataWithLength:w * h * 4];
  if (p->mode == 'D' || p->mode == 'E') {
    Backing *back = [[Backing alloc] initWithDevice:p->device width:w height:h];
    [p render:back->target drawable:nil];
    CHECK(IOSurfaceLock(back->surface, kIOSurfaceLockReadOnly, NULL) == 0);
    size_t stride = IOSurfaceGetBytesPerRow(back->surface);
    for (int y = 0; y < h; y++)
      memcpy((char *)out.mutableBytes + y * w * 4,
             (const char *)IOSurfaceGetBaseAddress(back->surface) + y * stride,
             w * 4);
    CHECK(IOSurfaceUnlock(back->surface, kIOSurfaceLockReadOnly, NULL) == 0);
  } else if (p->mode == 'C') {
    MTLTextureDescriptor *d = [MTLTextureDescriptor
        texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                     width:w
                                    height:h
                                 mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> target = [p->device newTextureWithDescriptor:d];
    [p render:target drawable:nil];
    [target getBytes:out.mutableBytes
         bytesPerRow:w * 4
          fromRegion:MTLRegionMake2D(0, 0, w, h)
         mipmapLevel:0];
  } else {
    CGContextRef c = bitmap(op.width, op.height, scale);
    [p drawCG:c];
    memcpy(out.mutableBytes, CGBitmapContextGetData(c), out.length);
    CGContextRelease(c);
  }
  return out;
}

// Independent checks of every shape, blank margin, clipping and ink in each
// full row.
static void geometry(NSData *a, Step op, int s) {
  const uint32_t *px = a.bytes;
  int w = op.width * s, h = op.height * s, ink[Rows] = {0};
  for (int y = 0; y < h; y++) {
    int absolute = y + op.scroll * s, i = absolute / (RowHeight * s);
    Shape shape = shapes[i];
    int local = RowHeight * s - 1 - absolute % (RowHeight * s);
    for (int x = 0; x < w; x++) {
      uint32_t color = px[y * w + x];
      CHECK((color >> 24) == 255);
      if (x < TextX * s || x >= w - 4 * s) {
        BOOL inside = CGRectContainsPoint(
            shape.box, CGPointMake((x + .5) / s, (local + .5) / s));
        CHECK(color == (inside ? (0xff000000u | shape.rgb) : 0xffffffffu));
      } else if (color != 0xffffffffu)
        ink[i]++;
    }
  }
  for (int i = (op.scroll + RowHeight - 1) / RowHeight;
       i < (op.scroll + op.height) / RowHeight; i++)
    CHECK(ink[i] > 100 * s * s);
}

static int compare(NSData *a, NSData *b, int frame, char mode, int s) {
  CHECK(a.length == b.length);
  const uint8_t *p = a.bytes, *q = b.bytes;
  int maxDiff = 0;
  for (NSUInteger i = 0; i < a.length; i++) {
    int delta = abs(p[i] - q[i]);
    if (delta > 1) {
      fprintf(stderr, "frame=%d mode=%c scale=%d x=%lu y=%lu A=%d actual=%d\n",
              frame, mode, s, i / 4 % (steps[frame].width * s),
              i / 4 / (steps[frame].width * s), p[i], q[i]);
      CHECK(delta <= 1);
    }
    maxDiff = MAX(maxDiff, delta);
  }
  return maxDiff;
}

void verify(void) {
  @autoreleasepool {
    Painter *a = [[Painter alloc] initWithMode:'A'],
            *b = [[Painter alloc] initWithMode:'B'],
            *c = [[Painter alloc] initWithMode:'C'],
            *d = [[Painter alloc] initWithMode:'D'],
            *e = [[Painter alloc] initWithMode:'E'];
    printf("device=%s\n", c->device.name.UTF8String);
    int maxB = 0, maxC = 0, maxD = 0;
    for (int pass = 0; pass < 3; pass++) {
      int s = pass == 1 ? 2 : 1;
      int changed = 0, reused = 0, wraps = 0;
      NSData *initial = nil;
      int count = pass == 2 ? 1 : Frames;
      for (int n = 0; n < count; n++)
        @autoreleasepool {
          Step op = steps[n];
          NSData *ref = pixels(a, op, s);
          NSData *second = pixels(b, op, s);
          NSData *third = pixels(c, op, s);
          NSData *fourth = pixels(d, op, s);
          maxD = MAX(maxD, compare(ref, fourth, n, 'D', s));
          CHECK([third isEqual:fourth]);
          NSData *fifth = pixels(e, op, s);
          if (![fourth isEqual:fifth]) {
            compare(fourth, fifth, n, 'E', s);
            CHECK([fourth isEqual:fifth]);
          }
          Sample *r = e->sample;
          CHECK(r->patched == r->built && r->pieces >= 1 && r->pieces <= 2);
          CHECK(r->hits + r->built == r->last - r->first + 1);
          if (!n)
            CHECK(r->patched == 15 && !r->hits);
          if (op.phase == 2)
            CHECK(r->patched == 1 && r->hits == 14);
          if (op.phase == 3)
            CHECK(!r->patched && r->pieces == 1);
          if (op.phase == 4 && r->pieces == 2)
            wraps++;
          if (n >= 278 && n <= 288) {
            changed += r->patched;
            reused += r->hits;
          }
          CHECK(d->sample->built == c->sample->built &&
                d->sample->hits == c->sample->hits);
          geometry(ref, op, s);
          maxB = MAX(maxB, compare(ref, second, n, 'B', s));
          maxC = MAX(maxC, compare(ref, third, n, 'C', s));
          CHECK(b->sample->built == c->sample->built &&
                b->sample->hits == c->sample->hits);
          if (!n) {
            initial = ref;
            CHECK(b->sample->built == 15);
          }
          if (op.phase == 2) {
            CHECK(b->sample->built == 1);
            CHECK([ref isEqual:initial] == !op.edit);
          }
          if (op.phase == 3)
            CHECK(b->sample->built == 0);
          if (op.phase == 5)
            CHECK(b->sample->built == b->sample->last - b->sample->first + 1);
          if (op.phase == 6)
            CHECK([ref isEqual:initial]);
        }
      if (pass < 2) {
        CHECK(changed && reused && changed + reused == 154 && wraps);
        printf(
            "E scale=%d exact=%d resize_changed=%d resize_reused=%d wraps=%d\n",
            s, count, changed, reused, wraps);
      }
      printf(
          "scale=%d frames=%d max_delta_B=%d max_delta_C=%d max_delta_D=%d\n",
          s, count, maxB, maxC, maxD);
    }
    [a stop];
    [b stop];
    [c stop];
    [d stop];
    [e stop];
    CHECK(!e->regions);
    // Mixed jumps, odd offsets, reversal, clipping, growth, scale switches.
    Painter *direct = [[Painter alloc] initWithMode:'C'];
    Painter *retained = [[Painter alloc] initWithMode:'E'];
    for (int j = 0; j < 96; j++)
      @autoreleasepool {
        int zoom = 1 + (j / 32) % 2;
        int width = 733 - 19 * (j % 17);
        Step op = {.phase = 7,
                   .scroll = (j % 8 == 0 ? 0 : (j * 47) % 3500),
                   .width = width,
                   .height = 233 + (j * 41) % 287,
                   .edit = j % 2};
        NSData *ref = pixels(direct, op, zoom);
        CHECK([ref isEqual:pixels(retained, op, zoom)]);
      }
    [direct stop];
    [retained stop];
    puts("E stress_exact=96");
  }
  CHECK(!liveSurfaces && !liveRows && !inFlight && !livePainters);
}
