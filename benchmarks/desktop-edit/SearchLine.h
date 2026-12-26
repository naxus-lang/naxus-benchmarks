#import "../desktop-graphics/surface.h"
#import "EditBuffer.h"
@implementation Sample
@end

// Logical positions use one CTLine. Only visible tiles occupy GPU memory.
enum { Tile = 256, Pad = 6 };
@interface SearchLine : NSObject
@property(strong) EditBuffer *buffer;
@property(strong) CALayer *image, *caret;
@property(strong) NSColor *ink, *paper;
@property(strong) NSFont *font;
@property NSUInteger built;
@end

@implementation SearchLine {
  CTLineRef line;
  SurfacePool *pool;
  id<MTLCommandQueue> queue;
  NSDictionary *tiles;
  NSArray *shape, *paint;
  CGFloat height, scale;
}
- (instancetype)init {
  if ((self = [super init])) {
    _buffer = [EditBuffer new];
    _image = [CALayer layer];
    _caret = [CALayer layer];
    _caret.backgroundColor = NSColor.systemBlueColor.CGColor;
    pool = [SurfacePool new];
    queue = [MTLCreateSystemDefaultDevice() newCommandQueue];
    CHECK(queue);
  }
  return self;
}
- (void)dealloc {
  if (line)
    CFRelease(line);
}
- (CGFloat)x:(NSUInteger)i {
  return line ? CTLineGetOffsetForStringIndex(line, i, NULL) : 0;
}
- (NSRect)rect:(NSRange)range {
  CGFloat start = [self x:range.location];
  CGFloat end = [self x:NSMaxRange(range)];
  return NSMakeRect(Pad + start - _buffer.scroll, (height - 20) / 2,
                    MAX(1, end - start), 20);
}
- (NSUInteger)indexAt:(CGFloat)x {
  if (!line)
    return 0;
  CGFloat local = x - Pad + _buffer.scroll;
  if (local <= 0)
    return 0;
  CFIndex i = CTLineGetStringIndexForPosition(line, CGPointMake(local, 0));
  return i == kCFNotFound ? _buffer.text.length : (NSUInteger)i;
}
- (id<MTLTexture>)tile:(int)n pixels:(int)h {
  _built++;
  NSMutableData *pixels = [NSMutableData dataWithLength:Tile * h * 4];
  CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CGContextRef c = CGBitmapContextCreate(
      pixels.mutableBytes, Tile, h, 8, Tile * 4, space,
      kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
  CGColorSpaceRelease(space);
  CHECK(c);
  CGContextSetFillColorWithColor(c, _paper.CGColor);
  CGContextFillRect(c, CGRectMake(0, 0, Tile, h));
  CGContextTranslateCTM(c, -n * Tile, 0);
  CGContextScaleCTM(c, scale, scale);
  NSRange selected = _buffer.selection;
  if (selected.length) {
    CGContextSetRGBFillColor(c, 0.68, 0.83, 1, 1);
    CGContextFillRect(
        c, CGRectMake(
               [self x:selected.location], (height - 20) / 2,
               [self x:NSMaxRange(selected)] - [self x:selected.location], 20));
  }
  CGContextSetTextPosition(
      c, 0,
      round((height - _font.ascender - _font.descender) / 2 * scale) / scale);
  CTLineDraw(line, c);
  if (_buffer.marked.length) {
    NSRange r = _buffer.marked;
    CGContextSetFillColorWithColor(c, _ink.CGColor);
    CGContextFillRect(
        c, CGRectMake([self x:r.location], (height - 20) / 2,
                      [self x:NSMaxRange(r)] - [self x:r.location], 1));
  }
  CGContextRelease(c);
  MTLTextureDescriptor *d = [MTLTextureDescriptor
      texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                   width:Tile
                                  height:h
                               mipmapped:NO];
  d.storageMode = MTLStorageModeShared;
  id<MTLTexture> texture = [queue.device newTextureWithDescriptor:d];
  CHECK(texture);
  [texture replaceRegion:MTLRegionMake2D(0, 0, Tile, h)
             mipmapLevel:0
               withBytes:pixels.bytes
             bytesPerRow:Tile * 4];
  return texture;
}
- (void)show:(NSSize)size scale:(CGFloat)s focus:(BOOL)focus {
  int w = floor((size.width - 2 * Pad) * s), h = floor(size.height * s);
  if (w < 2 || h < 1 || !_font || !_ink || !_paper)
    return;
  height = h / s;
  scale = s;
  NSArray *key = @[ _buffer.text, _font, _ink ];
  if (![shape isEqual:key]) {
    shape = key;
    NSAttributedString *str =
        [[NSAttributedString alloc] initWithString:_buffer.text
                                        attributes:@{
                                          NSFontAttributeName : _font,
                                          NSForegroundColorAttributeName : _ink
                                        }];
    if (line)
      CFRelease(line);
    line =
        CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)str);
  }
  NSRange selection = _buffer.selection;
  NSArray *style = @[
    shape, _paper, @(s), @(h),
    [NSValue valueWithRange:selection.length ? selection : NSMakeRange(0, 0)],
    [NSValue valueWithRange:_buffer.marked]
  ];
  if (![paint isEqual:style]) {
    tiles = nil;
    paint = style;
  }
  CGFloat visible = w / s - 1;
  CGFloat cursor = [self x:_buffer.cursor];
  CGFloat right = [self x:_buffer.text.length];
  _buffer.scroll =
      round(s *
            MAX(0, MIN(right - visible,
                       MAX(cursor - visible, MIN(cursor, _buffer.scroll))))) /
      s;
  int offset = (int)round(s * _buffer.scroll);
  Sample *sample = [Sample new];
  Backing *back = [pool acquireWidth:w
                              height:h
                              device:queue.device
                              sample:sample];
  NSMutableDictionary *next = [NSMutableDictionary new];
  id<MTLCommandBuffer> cmd = [queue commandBuffer];
  id<MTLBlitCommandEncoder> blit = [cmd blitCommandEncoder];
  for (int x = 0; x < w;) {
    int n = (x + offset) / Tile, left = (x + offset) % Tile,
        count = MIN(Tile - left, w - x);
    id<MTLTexture> src = tiles[@(n)] ?: [self tile:n pixels:h];
    next[@(n)] = src;
    [blit copyFromTexture:src
              sourceSlice:0
              sourceLevel:0
             sourceOrigin:MTLOriginMake(left, 0, 0)
               sourceSize:MTLSizeMake(count, h, 1)
                toTexture:back->target
         destinationSlice:0
         destinationLevel:0
        destinationOrigin:MTLOriginMake(x, 0, 0)];
    x += count;
  }
  tiles = next;
  [blit endEncoding];
  [cmd commit];
  [cmd waitUntilCompleted];
  CHECK(cmd.status == MTLCommandBufferStatusCompleted);
  sample.finished = YES;
  [CATransaction begin];
  [CATransaction setDisableActions:YES];
  _image.contentsScale = s;
  _image.frame = CGRectMake(Pad, 0, w / s, height);
  [pool present:back on:_image];
  _caret.hidden = !focus || selection.length;
  _caret.frame = [self rect:NSMakeRange(_buffer.cursor, 0)];
  [CATransaction commit];
}
@end
