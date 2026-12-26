#import "observe.h"
#import "surface.h"

static uint64_t resident(void) {
  mach_task_basic_info_data_t info;
  mach_msg_type_number_t count = MACH_TASK_BASIC_INFO_COUNT;
  CHECK(task_info(mach_task_self(), MACH_TASK_BASIC_INFO, (task_info_t)&info,
                  &count) == KERN_SUCCESS);
  return info.resident_size;
}

static void pump(double seconds) {
  double end = now() + seconds * 1000;
  do
    @autoreleasepool {
      NSEvent *e = [NSApp
          nextEventMatchingMask:NSEventMaskAny
                      untilDate:[NSDate dateWithTimeIntervalSinceNow:.002]
                         inMode:NSDefaultRunLoopMode
                        dequeue:YES];
      if (e)
        [NSApp sendEvent:e];
      [NSApp updateWindows];
    }
  while (now() < end);
}

static int late, links;
@interface Driver : NSObject {
@public
  NSWindow *window;
  CALayer *layer;
  SurfacePool *pool;
  CADisplayLink *link;
  Painter *p;
  Sample *records[Frames];
  int n;
  BOOL closed, memory;
}
@end

@implementation Driver
- (void)tick:(CADisplayLink *)source {
  @autoreleasepool {
    if (closed) {
      late++;
      return;
    }
    CHECK(n < Frames);
    double begin = now();
    Sample *r = records[n] = [Sample new];
    r->request = begin;
    r->period = 1000 * (source.targetTimestamp - source.timestamp);
    r->target = 1000 * source.targetTimestamp;
    r->visible = (window.occlusionState & NSWindowOcclusionStateVisible) != 0;
    Step step = steps[n];
    CGSize size = CGSizeMake(step.width, step.height);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    if (!CGSizeEqualToSize(window.contentView.bounds.size, size))
      [window setContentSize:size];
    CHECK(CGSizeEqualToSize(window.contentView.bounds.size, size));
    CGFloat scale = window.backingScaleFactor;
    CHECK(scale == 1 || scale == 2);
    layer.frame = CGRectMake(0, 0, size.width, size.height);
    layer.contentsScale = scale;
    [p prepare:step scale:scale sample:r];
    if (p->mode == 'C') {
      CAMetalLayer *metal = (CAMetalLayer *)layer;
      CGSize pixels = CGSizeMake(step.width * scale, step.height * scale);
      if (!CGSizeEqualToSize(metal.drawableSize, pixels))
        metal.drawableSize = pixels;
      double before = now();
      id<CAMetalDrawable> drawable = [metal nextDrawable];
      r->wait = now() - before;
      CHECK(drawable);
      [p render:drawable.texture drawable:drawable];
    } else if (p->mode == 'D' || p->mode == 'E') {
      Backing *back = [pool acquireWidth:step.width * scale
                                  height:step.height * scale
                                  device:p->device
                                  sample:r];
      [p render:back->target drawable:nil];
      [pool present:back on:layer];
    } else {
      [layer setNeedsDisplay];
      [layer displayIfNeeded];
      CHECK(layer.contents);
    }
    [CATransaction commit];
    [CATransaction flush];
    r->submit = now();
    r->cpu = r->submit - begin;
    if (memory)
      r->rss = resident();
    n++;
    CHECK(p->draws == n);
    if (n == Frames)
      link.paused = YES;
  }
}
- (void)open:(char)mode {
  p = [[Painter alloc] initWithMode:mode];
  window = [[NSWindow alloc]
      initWithContentRect:NSMakeRect(0, 0, 720, 420)
                styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskResizable |
                          NSWindowStyleMaskMiniaturizable
                  backing:NSBackingStoreBuffered
                    defer:NO];
  window.releasedWhenClosed = NO;
  window.level = NSFloatingWindowLevel;
  window.ignoresMouseEvents = YES;
  window.title = @"Naxus Graphics · 2D 描画比較";
  window.colorSpace = NSColorSpace.sRGBColorSpace;
  [window center];
  // Match the refresh characteristics of the original built-in display.
  for (NSScreen *screen in NSScreen.screens) {
    CGDirectDisplayID did =
        [screen.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
    if (CGDisplayIsBuiltin(did)) {
      NSRect rect = screen.visibleFrame;
      [window setFrameOrigin:NSMakePoint(floor(NSMidX(rect) -
                                               window.frame.size.width / 2),
                                         floor(NSMidY(rect) -
                                               window.frame.size.height / 2))];
      break;
    }
  }
  NSView *view = window.contentView;
  view.layer = [CALayer layer];
  view.wantsLayer = YES;
  if (mode == 'C') {
    CAMetalLayer *m = [CAMetalLayer layer];
    m.device = p->device;
    m.pixelFormat = MTLPixelFormatBGRA8Unorm;
    m.colorspace = window.colorSpace.CGColorSpace;
    m.displaySyncEnabled = YES;
    layer = m;
  } else {
    layer = [CALayer layer];
    if (mode == 'D' || mode == 'E')
      pool = [SurfacePool new];
    else
      layer.delegate = p;
    layer.contentsFormat = kCAContentsFormatRGBA8Uint;
  }
  layer.opaque = YES;
  [view.layer addSublayer:layer];
  [window orderFrontRegardless];
#ifdef NX_OBSERVE
  [CATransaction flush];
  pump(.10);
  beginObservation(window);
  pump(.10);
#endif
  link = [view displayLinkWithTarget:self selector:@selector(tick:)];
  CHECK(link);
  links++;
  [link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
}
- (void)close {
  closed = YES;
  [link invalidate];
  link = nil;
  links--;
  layer.delegate = nil;
  [layer removeFromSuperlayer];
  [p stop];
  layer.contents = nil;
  pool = nil;
  [window orderOut:nil];
  [window close];
  [CATransaction flush];
}
@end

static void report(Driver *d) {
  struct rusage usage;
  CHECK(!getrusage(RUSAGE_SELF, &usage));
  NSScreen *s = d->window.screen;
  CGDirectDisplayID display =
      [s.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
  printf("META %u %zu %zu %ld %.6f %.6f %ld %lu\n", display,
         (size_t)s.frame.size.width, (size_t)s.frame.size.height,
         (long)s.maximumFramesPerSecond, d->p->metalSetup, d->p->shaders,
         usage.ru_maxrss, (unsigned long)NSScreen.screens.count);
  puts("i,phase,offset,width,height,edit,scale,visible,request,submit,cpu,"
       "target,period,first,last,layouts,built,hits,raster,upload,bytes,wait,"
       "gpuStart,gpuEnd,completed,notified,presented,rss,surfaceID,reused,busy,"
       "surfaces,scheduling,patched,pieces,storeBytes,reflow");
  for (int i = 0; i < d->n; i++) {
    Sample *r = d->records[i];
    Step op = steps[i];
    printf("%d,%d,%d,%d,%d,%d,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%d,%d,%d,%d,%."
           "6f,%.6f,%d,%.6f,%.6f,%.6f,%.6f,%d,%.6f,%llu,%u,%d,%d,%d,%.6f,%d,%d,"
           "%d,%d\n",
           i, op.phase, op.scroll, op.width, op.height, op.edit, r->scale,
           r->visible, r->request, r->submit, r->cpu, r->target, r->period,
           r->first, r->last, r->layouts, r->built, r->hits, r->raster,
           r->upload, r->bytes, r->wait, r->gpuStart, r->gpuEnd, r->completed,
           r.notified, r.presented, r->rss, r->surfaceID, r->reused, r->busy,
           r->surfaces, r->scheduling, r->patched, r->pieces, r->storeBytes,
           r->reflow);
  }
}

void windowTest(char mode, NSString *test) {
  BOOL check = [test isEqual:@"life"];
  CHECK(check || [test isEqual:@"memory"] || [test isEqual:@"timing"]);
  [NSApplication sharedApplication];
  [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
  [NSApp finishLaunching];
  for (int trial = 0; trial < (check ? 3 : 1); trial++) {
    __weak NSWindow *weakWindow;
    __weak CALayer *weakLayer;
    __weak Driver *weakDriver;
    __weak CADisplayLink *weakLink;
    @autoreleasepool {
      Driver *d = [Driver new];
      d->memory = [test isEqual:@"memory"];
      [d open:mode];
      weakWindow = d->window;
      weakLayer = d->layer;
      weakDriver = d;
      weakLink = d->link;
      double deadline = now() + 15000;
      BOOL restored = NO;
      while (d->n < Frames && now() < deadline) {
        pump(0);
        if (check && trial == 0 && d->n >= 25 && !restored) {
          d->link.paused = YES;
          [d->window miniaturize:nil];
          pump(.55);
          CHECK(d->window.miniaturized);
          [d->window deminiaturize:nil];
          [d->window orderFrontRegardless];
          pump(.55);
          CHECK(!d->window.miniaturized && d->window.visible);
          d->link.paused = NO;
          restored = YES;
        }
      }
      if (d->n != Frames)
        fprintf(stderr, "timeout at %d frames\n", d->n);
      CHECK(d->n == Frames && d->window.visible && d->p->draws == Frames);
      if (!check) {
        pump(.12);
        CHECK(!dispatch_group_wait(
            d->p->pending, dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC)));
#ifdef NX_OBSERVE
        endObservation();
        pump(.15);
#endif
        report(d);
      }
      [d close];
      CHECK(!d->window.visible);
      if (check)
        CHECK(d->records[Frames - 1]->scale == d->window.backingScaleFactor);
      if (check)
        printf("trial=%d restored=%d frames=%d\n", trial, restored, d->n);
    }
    pump(.08);
    fprintf(stderr,
            "released window=%d layer=%d driver=%d link=%d painter=%d rows=%d "
            "inFlight=%d links=%d late=%d rss=%llu\n",
            !weakWindow, !weakLayer, !weakDriver, !weakLink, livePainters,
            liveRows, inFlight, links, late, resident());
    if (mode == 'D' || mode == 'E')
      fprintf(stderr, "liveSurfaces=%d\n", liveSurfaces);
#ifdef NX_OBSERVE
    // Preserve a failed lifetime check as a distinct diagnostic outcome.
    for (int spin = 0; spin < 10; spin++)
      @autoreleasepool {
        if (!weakWindow)
          break;
        pump(.10);
      }
    CHECK(!weakLayer && !weakDriver && !weakLink && !liveSurfaces &&
          !livePainters && !liveRows && !inFlight && !links && !late);
    if (weakWindow) {
      fprintf(stderr, "OBS_WINDOW_RETAINED\n");
      exit(4);
    }
#endif
    CHECK(!weakWindow && !weakLayer && !weakDriver && !weakLink &&
          !liveSurfaces && !livePainters && !liveRows && !inFlight && !links &&
          !late);
  }
}
