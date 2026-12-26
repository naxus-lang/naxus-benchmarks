#import "observe.h"
#import "scene.h"

_Atomic int liveRows, livePainters;
@implementation Sample
@end
@implementation Row
- (instancetype)init {
  if ((self = [super init]))
    liveRows++;
  return self;
}
- (void)dealloc {
  if (typesetter)
    CFRelease(typesetter);
  if (line)
    CFRelease(line);
  if (image)
    CGImageRelease(image);
  liveRows--;
}
@end

CGContextRef bitmap(int w, int h, int scale) {
  CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CGContextRef c = CGBitmapContextCreate(
      NULL, w * scale, h * scale, 8, w * scale * 4, space,
      kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
  CGColorSpaceRelease(space);
  CHECK(c);
  CGContextScaleCTM(c, scale, scale);
  return c;
}

static void text(CGContextRef c, CTLineRef line, int y) {
  CGContextSetShouldSmoothFonts(c, false);
  CGContextSetTextMatrix(c, CGAffineTransformIdentity);
  CGContextSetTextPosition(c, TextX, y + 8);
  CTLineDraw(line, c);
}

@implementation Painter {
  NSDictionary *style;
}
- (instancetype)initWithMode:(char)m {
  if ((self = [super init])) {
    livePainters++;
    mode = m;
    style = @{
      NSFontAttributeName : [NSFont systemFontOfSize:16],
      NSForegroundColorAttributeName : NSColor.blackColor
    };
    pending = dispatch_group_create();
    if (m == 'C' || m == 'D' || m == 'E')
      [self setupGPU];
  }
  return self;
}
- (void)dealloc {
  livePainters--;
}

- (Row *)makeRow:(int)i {
  Row *r = [Row new];
  NSString *str = (op.edit && i == 4) ? replacement : labels[i];
  NSAttributedString *a = [[NSAttributedString alloc] initWithString:str
                                                          attributes:style];
  CTTypesetterRef t =
      CTTypesetterCreateWithAttributedString((__bridge CFAttributedStringRef)a);
  CFIndex n = CTTypesetterSuggestClusterBreak(t, 0, op.width - TextX - 8);
  CHECK(n > 0);
  r->line = CTTypesetterCreateLine(t, CFRangeMake(0, n));
  if (mode == 'E') {
    r->typesetter = t;
    r->clusters = n;
  } else
    CFRelease(t);
  sample->layouts++;
  if (mode != 'A') {
    double start = now();
    CGContextRef c = bitmap(op.width, RowHeight, scale);
    CGContextClearRect(c, CGRectMake(0, 0, op.width, RowHeight));
    text(c, r->line, 0);
    CGContextFlush(c);
    sample->built++;
    if (mode == 'B')
      r->image = CGBitmapContextCreateImage(c);
    sample->raster += now() - start;
    if (mode == 'C' || mode == 'D' || mode == 'E')
      [self uploadRow:r context:c];
    CGContextRelease(c);
  }
  return r;
}

// Retain only visible rows and a four-row margin. No prefetch.
- (void)prepare:(Step)step scale:(int)s sample:(Sample *)result {
  CHECK(!stopped && (s == 1 || s == 2));
  int first = step.scroll / RowHeight,
      last = (step.scroll + step.height - 1) / RowHeight;
  CHECK(first >= 0 && last < Rows);
  BOOL reset = scale != s;
  if (mode == 'E') {
    // Reserve up to one partial band at either edge plus four rows each
    // side. Live rows in this interval cannot alias modulo slots.
    int needed = MIN(Rows, (step.height + 2 * (RowHeight - 1)) / RowHeight + 8);
    if (reset || capacity < step.width || slots < needed) {
      regions = nil;
      capacity = step.width;
      slots = needed;
      reset = YES;
    }
  }
  for (int i = 0; i < Rows; i++) {
    if (!cache[i])
      continue;
    if (i < first - 4 || i > last + 4 || reset ||
        (i == 4 && op.edit != step.edit)) {
      cache[i] = nil;
    } else if (op.width != step.width) {
      // The layout is a non-justified prefix. On shrink it is identical
      // iff its cluster break is unchanged. Growth can expose clipped ink.
      if (mode == 'E' && step.width < op.width) {
        result->reflow++;
        if (CTTypesetterSuggestClusterBreak(cache[i]->typesetter, 0,
                                            step.width - TextX - 8) ==
            cache[i]->clusters)
          continue;
      }
      cache[i] = nil;
    }
  }
  op = step;
  scale = s;
  sample = result;
  sample->first = first;
  sample->last = last;
  sample->scale = s;
  for (int i = first; i <= last; i++) {
    if (!cache[i])
      cache[i] = [self makeRow:i];
    else if (mode != 'A')
      sample->hits++;
  }
}
- (void)drawLayer:(CALayer *)layer inContext:(CGContextRef)c {
  CHECK(layer.contentsScale == scale);
  [self drawCG:c];
}
- (void)drawCG:(CGContextRef)c {
  CHECK(!stopped && (mode == 'A' || mode == 'B'));
  draws++;
  CGContextSaveGState(c);
  CGContextSetRGBFillColor(c, 1, 1, 1, 1);
  CGContextFillRect(c, CGRectMake(0, 0, op.width, op.height));
  CGContextSetInterpolationQuality(c, kCGInterpolationNone);
  for (int i = sample->first; i <= sample->last; i++) {
    int y = op.height - (i + 1) * RowHeight + op.scroll;
    Shape a = shapes[i];
    int rgb = a.rgb;
    CGContextSetRGBFillColor(c, (rgb >> 16) / 255., ((rgb >> 8) & 255) / 255.,
                             (rgb & 255) / 255., 1);
    CGContextFillRect(c, CGRectOffset(a.box, 0, y));
    if (mode == 'A')
      text(c, cache[i]->line, y);
    else
      CGContextDrawImage(c, CGRectMake(0, y, op.width, RowHeight),
                         cache[i]->image);
  }
#ifdef NX_OBSERVE
  for (int k = 0; k < Cells; k++) {
    int rgb = marker(k, draws - 1);
    CGContextSetRGBFillColor(c, (rgb >> 16) / 255., ((rgb >> 8) & 255) / 255.,
                             (rgb & 255) / 255., 1);
    CGContextFillRect(
        c, CGRectMake(Left, op.height - Top - (k + 1) * Cell, Cell, Cell));
  }
#endif
  CGContextRestoreGState(c);
}
- (void)stop {
  stopped = YES;
  CHECK(!dispatch_group_wait(
      pending, dispatch_time(DISPATCH_TIME_NOW, 3 * NSEC_PER_SEC)));
  for (int i = 0; i < Rows; i++)
    cache[i] = nil;
  regions = nil;
  sample = nil;
  queue = nil;
  pipeline = nil;
  device = nil;
}
@end
