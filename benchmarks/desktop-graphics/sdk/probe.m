#import "naxus_graphics_macos.h"
#import "naxus_platform_macos.h"
#import "scene.h"
@import IOSurface;

// Mode A provides Core Text layout and a separate full-frame reference.
// Only the SDK creates GPU resources. The scene has immutable shapes.
typedef struct {
  __unsafe_unretained Painter *reference;
  int paints, failAt;
} Scene;

static uint64_t key(void *ctx, int i) {
  Painter *p = ((Scene *)ctx)->reference;
  return 2 * CTLineGetStringRange(p->cache[i]->line).length +
         (i == 4 && p->op.edit);
}
static bool paint(void *ctx, int i, void *pixels, size_t bytes) {
  Scene *scene = ctx;
  if (++scene->paints == scene->failAt)
    return false;
  Painter *p = scene->reference;
  int w = p->op.width, s = p->scale;
  if (bytes != (size_t)w * s * RowHeight * s * 4)
    return false;
  CGContextRef c = bitmap(w, RowHeight, s);
  CGContextSetRGBFillColor(c, 1, 1, 1, 1);
  CGContextFillRect(c, CGRectMake(0, 0, w, RowHeight));
  int rgb = shapes[i].rgb;
  CGContextSetRGBFillColor(c, (rgb >> 16) / 255., ((rgb >> 8) & 255) / 255.,
                           (rgb & 255) / 255., 1);
  CGContextFillRect(c, shapes[i].box);
  CGContextSetShouldSmoothFonts(c, false);
  CGContextSetTextPosition(c, TextX, 8);
  CTLineDraw(p->cache[i]->line, c);
  memcpy(pixels, CGBitmapContextGetData(c), bytes);
  CGContextRelease(c);
  return true;
}

static void checkFrame(NXMacGraphics *g, Painter *a, Step op, int s) {
  [a prepare:op scale:s sample:[Sample new]];
  Scene scene = {a, 0, 0};
  NXGraphicsFrame f = {op.width, op.height, s,   op.scroll, RowHeight,
                       Rows,     &scene,    key, paint};
  __weak id previous = g.retainedBands;
  CHECK([g draw:f]);
  if (g.reused)
    CHECK(previous && previous == g.retainedBands);
  CHECK(g.submitted == g.completed && scene.paints == g.updated);
  CHECK(g.updated + g.reused == a->sample->last - a->sample->first + 1);
  CHECK(
      g.layer.contentsScale == s &&
      CGRectEqualToRect(g.layer.bounds, CGRectMake(0, 0, op.width, op.height)));
  IOSurfaceRef surface = (__bridge IOSurfaceRef)g.layer.contents;
  int w = op.width * s, h = op.height * s;
  CHECK(surface && IOSurfaceGetWidth(surface) == (size_t)w &&
        IOSurfaceGetHeight(surface) == (size_t)h);
  CGContextRef full = bitmap(op.width, op.height, s);
  [a drawCG:full];
  CHECK(!IOSurfaceLock(surface, kIOSurfaceLockReadOnly, NULL));
  for (int y = 0; y < h; y++)
    CHECK(!memcmp((char *)IOSurfaceGetBaseAddress(surface) +
                      y * IOSurfaceGetBytesPerRow(surface),
                  (char *)CGBitmapContextGetData(full) + y * w * 4, w * 4));
  CHECK(!IOSurfaceUnlock(surface, kIOSurfaceLockReadOnly, NULL));
  CGContextRelease(full);
}

static void replay(void) {
  NXMacGraphics *g = [NXMacGraphics new];
  Painter *a = [[Painter alloc] initWithMode:'A'];
  CHECK(g && ![g draw:(NXGraphicsFrame){0}]);
  for (int s = 1; s <= 2; s++) {
    int changed = 0, hits = 0;
    for (int n = 0; n < Frames; n++)
      @autoreleasepool {
        Step op = steps[n];
        checkFrame(g, a, op, s);
        if (!n)
          CHECK(g.updated == 15 && !g.reused);
        if (n == 1)
          CHECK(!g.updated && g.reused == 15);
        if (op.phase == 2)
          CHECK(g.updated == 1 && g.reused == 14);
        if (op.phase == 3)
          CHECK(!g.updated);
        if (op.phase == 5 && op.width < steps[n - 1].width) {
          changed += g.updated;
          hits += g.reused;
        }
      }
    CHECK(changed && hits && changed + hits == 154);
    printf("exact scale=%d frames=%d resize_updated=%d reused=%d\n", s, Frames,
           changed, hits);
  }
  id old = g.layer.contents;
  Scene bad = {a, 0, 2};
  NXGraphicsFrame f = {720, 420, 2, 0, RowHeight, Rows, &bad, key, paint};
  f.scroll = Rows * RowHeight - f.height + 1;
  CHECK(![g draw:f] && !bad.paints);
  f.scroll = 0;
  f.scale = 1;
  [a prepare:steps[0] scale:1 sample:[Sample new]];
  CHECK(![g draw:f] && bad.paints == 2 && g.layer.contents == old &&
        g.submitted == 2 * Frames);
  checkFrame(g, a, steps[0], 1);
  CHECK(g.updated == 15);
  [g stop];
  CHECK(![g draw:f] && !g.layer.contents);
  [a stop];
}

// Edit and restore, scroll by a partial row, jump, shrink twice, restore.
static const int sequence[] = {0, 25, 60, 2, 192, 277, 278, 283, 289};
enum { WindowFrames = sizeof(sequence) / sizeof(sequence[0]) };
@interface GraphicsProbe : NXMacWindowHost
@property(strong) NXMacGraphics *graphics;
@property(strong) Painter *reference;
@property Step op;
@property int resizes;
@end

static NXReply deliver(void *ctx, const NXPlatformEvent *e) {
  GraphicsProbe *host = (__bridge GraphicsProbe *)ctx;
  if (e->kind == NXRequestClose || e->kind == NXRequestQuit)
    return NXAccept;
  if (e->kind == NXResize && host.graphics) {
    Step op = host.op;
    op.width = e->width;
    op.height = e->height;
    host.op = op;
    checkFrame(host.graphics, host.reference, op, e->scale);
    host.resizes++;
  }
  return NXContinue;
}
static void idle(void *ctx, const atomic_bool *cancel) {
  (void)ctx;
  (void)cancel;
}
static __weak id bands;
static __weak NXMacGraphics *renderer;
static __weak NSWindow *window;
@implementation GraphicsProbe
- (void)installContent {
  self.window.title = @"Naxus Graphics";
  self.window.contentView.wantsLayer = YES;
  self.reference = [[Painter alloc] initWithMode:'A'];
  self.graphics = [NXMacGraphics new];
  renderer = self.graphics;
  window = self.window;
  [self.window.contentView.layer addSublayer:self.graphics.layer];
}
- (void)opened {
  dispatch_async(dispatch_get_main_queue(), ^{
    self.op = steps[0];
    [self.window setContentSize:NSMakeSize(720, 420)];
    CHECK(self.resizes &&
          self.graphics.layer.superlayer == self.window.contentView.layer);
    [self advance:0];
  });
}
- (void)advance:(int)n {
  Step op = steps[sequence[n]];
  self.op = op;
  NSSize size = NSMakeSize(op.width, op.height);
  if (!NSEqualSizes(self.window.contentView.bounds.size, size)) {
    int before = self.resizes;
    [self.window setContentSize:size];
    CHECK(self.resizes > before &&
          NSEqualSizes(self.window.contentView.bounds.size, size));
  } else
    checkFrame(self.graphics, self.reference, op,
               self.window.backingScaleFactor);
  printf("window scale=%.0f %dx%d scroll=%d updated=%d reused=%d\n",
         self.window.backingScaleFactor, op.width, op.height, op.scroll,
         self.graphics.updated, self.graphics.reused);
  [CATransaction flush];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 50 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
                   CALayer *layer = self.graphics.layer;
                   CALayer *shown = layer.presentationLayer;
                   CHECK(shown && shown.contents == layer.contents);
                   CHECK(CGRectEqualToRect(shown.bounds, layer.bounds));
                   CHECK(shown.contentsScale == layer.contentsScale);
                   if (n + 1 == WindowFrames)
                     [self.window performClose:nil];
                   else
                     [self advance:n + 1];
                 });
}
- (void)accepted {
  CHECK(self.graphics.completed == self.graphics.submitted &&
        self.graphics.completed >= WindowFrames + 1);
  printf("resizes=%d submitted=%lu completed=%lu\n", self.resizes,
         self.graphics.submitted, self.graphics.completed);
  bands = self.graphics.retainedBands;
  CHECK(bands);
  [self.graphics stop];
  CHECK(!self.graphics.layer.contents && !self.graphics.layer.superlayer);
  self.graphics = nil;
  [self.reference stop];
  self.reference = nil;
}
@end

void verify(void) {
  @autoreleasepool {
    replay();
  }
  @autoreleasepool {
    GraphicsProbe *host = [GraphicsProbe new];
    NXPlatform platform = {(__bridge void *)host, deliver, idle, true};
    CHECK(![host run:platform]);
  }
  CHECK(!bands && !renderer && !window && !liveRows && !livePainters);
  puts("PASS released");
}
