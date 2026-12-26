#import "rows.h"

@implementation Sample
@end

@interface Viewport : NSView
@end
@implementation Viewport
- (NSView *)hitTest:(NSPoint)p {
  (void)p;
  return nil;
}
@end

@implementation RowsView {
  Viewport *viewport;
  id<MTLCommandQueue> queue;
  SurfacePool *pool;
  NSDictionary<NSNumber *, id<MTLTexture>> *cache;
  NSInteger oldSelection;
  NSString *oldPrefix;
  CGFloat oldScale;
  BOOL painting, pending;
}
- (BOOL)isFlipped {
  return YES;
}
- (instancetype)initWithFrame:(NSRect)frame {
  if ((self = [super initWithFrame:frame])) {
    queue = [MTLCreateSystemDefaultDevice() newCommandQueue];
    CHECK(queue);
    pool = [SurfacePool new];
    viewport = [Viewport new];
    viewport.layer = [CALayer layer];
    viewport.wantsLayer = YES;
    [self addSubview:viewport];
    _selected = -1;
    self.accessibilityLabel = @"Routes";
  }
  return self;
}
- (void)disconnect {
  [NSNotificationCenter.defaultCenter removeObserver:self];
  pool = nil;
  viewport.layer.contents = nil;
  cache = nil;
}
- (void)mouseDown:(NSEvent *)event {
  NSPoint point = [self convertPoint:event.locationInWindow fromView:nil];
  if (NSPointInRect(point, self.visibleRect)) {
    self.selected = floor(point.y / RowHeight);
    printf("selected=%ld first=%ld end=%ld\n", self.selected + 1, _first + 1,
           _end);
    [self refresh];
  }
}
// Rasterize only changed bands. Retain one Metal texture per visible row.
- (id<MTLTexture>)makeRow:(NSInteger)i width:(int)width scale:(int)s {
  int height = RowHeight * s;
  NSMutableData *pixels = [NSMutableData dataWithLength:width * height * 4];
  CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CGContextRef ctx = CGBitmapContextCreate(
      pixels.mutableBytes, width, height, 8, width * 4, space,
      kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
  CGColorSpaceRelease(space);
  CHECK(ctx);
  CGContextScaleCTM(ctx, s, s);
  BOOL active = i == self.selected;
  CGFloat shade = i % 2 ? 0.96 : 1;
  CGContextSetRGBFillColor(ctx, active ? 0.12 : shade, active ? 0.34 : shade,
                           active ? 0.52 : shade, 1);
  CGContextFillRect(ctx, CGRectMake(0, 0, width / s, RowHeight));
  NSString *label =
      [NSString stringWithFormat:@"%07ld    %@", i + 1, self.prefix];
  NSAttributedString *lineText = [[NSAttributedString alloc]
      initWithString:label
          attributes:@{
            NSFontAttributeName :
                [NSFont monospacedDigitSystemFontOfSize:14
                                                 weight:NSFontWeightRegular],
            NSForegroundColorAttributeName : active ? NSColor.whiteColor
                                                    : NSColor.blackColor
          }];
  CTLineRef line = CTLineCreateWithAttributedString(
      (__bridge CFAttributedStringRef)lineText);
  CGContextSetTextPosition(ctx, 10, 9);
  CTLineDraw(line, ctx);
  CFRelease(line);
  CGContextRelease(ctx);
  MTLTextureDescriptor *desc = [MTLTextureDescriptor
      texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                   width:width
                                  height:height
                               mipmapped:NO];
  desc.storageMode = MTLStorageModeShared;
  id<MTLTexture> texture = [queue.device newTextureWithDescriptor:desc];
  CHECK(texture);
  [texture replaceRegion:MTLRegionMake2D(0, 0, width, height)
             mipmapLevel:0
               withBytes:pixels.bytes
             bytesPerRow:width * 4];
  return texture;
}
- (void)refresh {
  if (!pool || !self.prefix)
    return;
  if (painting) {
    pending = YES;
    return;
  }
  painting = YES;
  do {
    pending = NO;
    [self compose];
  } while (pending && pool);
  painting = NO;
}
- (void)compose {
  NSRect r = self.visibleRect;
  if (NSIsEmptyRect(r))
    return;
  int s = MAX(1, self.window.backingScaleFactor);
  int y = floor(NSMinY(r) * s), bottom = ceil(NSMaxY(r) * s);
  int width = round(r.size.width * s), band = RowHeight * s;
  _first = y / band;
  _end = MIN(self.count, (bottom + band - 1) / band);
  if (_end <= _first || width <= 0)
    return;
  Sample *sample = [Sample new];
  Backing *back = [pool acquireWidth:width
                              height:bottom - y
                              device:queue.device
                              sample:sample];
  id<MTLCommandBuffer> buffer = [queue commandBuffer];
  id<MTLBlitCommandEncoder> blit = [buffer blitCommandEncoder];
  NSMutableDictionary *next = [NSMutableDictionary dictionary];
  NSMutableArray *changed = [NSMutableArray array];
  int covered = 0;
  for (NSInteger i = _first; i < _end; i++) {
    id<MTLTexture> t = cache[@(i)];
    if ((int)t.width != width || s != oldScale ||
        ![oldPrefix isEqual:self.prefix] ||
        (i == oldSelection) != (i == self.selected)) {
      t = [self makeRow:i width:width scale:s];
      [changed addObject:@(i)];
    }
    next[@(i)] = t;
    int start = MAX(y, (int)i * band),
        length = MIN(bottom, (int)(i + 1) * band) - start;
    [blit copyFromTexture:t
              sourceSlice:0
              sourceLevel:0
             sourceOrigin:MTLOriginMake(0, start - i * band, 0)
               sourceSize:MTLSizeMake(width, length, 1)
                toTexture:back->target
         destinationSlice:0
         destinationLevel:0
        destinationOrigin:MTLOriginMake(0, start - y, 0)];
    covered += length;
  }
  CHECK(covered == bottom - y);
  [blit endEncoding];
  [buffer commit];
  [buffer waitUntilCompleted];
  CHECK(buffer.status == MTLCommandBufferStatusCompleted);
  sample.finished = YES;
  cache = next;
  oldSelection = self.selected;
  oldScale = s;
  oldPrefix = self.prefix;
  _built = changed.count;
  _generated += _built;
  _updates = changed;
  [CATransaction begin];
  [CATransaction setDisableActions:YES];
  viewport.frame =
      NSMakeRect(0, (CGFloat)y / s, (CGFloat)width / s, (CGFloat)covered / s);
  viewport.layer.contentsScale = s;
  [pool present:back on:viewport.layer];
  [CATransaction commit];
}
@end
