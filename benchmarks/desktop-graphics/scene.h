@import AppKit;
@import CoreText;
@import Metal;
@import QuartzCore;
#include <mach/mach.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>

#define CHECK(x)                                                               \
  do {                                                                         \
    if (!(x)) {                                                                \
      fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #x);              \
      exit(2);                                                                 \
    }                                                                          \
  } while (0)
static inline double now(void) { return CACurrentMediaTime() * 1000; }
enum { RowHeight = 28, Rows = 160, Frames = 290, TextX = 40 };
typedef struct {
  CGRect box;
  int rgb;
} Shape;
typedef struct {
  int phase, scroll, width, height, edit;
} Step;
extern Shape shapes[Rows];
extern NSString *labels[Rows], *replacement;
extern Step steps[Frames];

@interface Sample : NSObject {
@public
  double request, submit, target, period, cpu, raster, upload, wait, gpuStart,
      gpuEnd, completed;
  int first, last, built, hits, layouts, bytes, scale, visible;
  int busy, reused, surfaces;
  int patched, pieces, storeBytes, reflow;
  uint32_t surfaceID;
  double scheduling;
  uint64_t rss;
}
@property(atomic) double presented;
@property(atomic) BOOL notified;
@property(atomic) BOOL finished;
@end

@interface Row : NSObject {
@public
  CTLineRef line;
  CTTypesetterRef typesetter;
  CFIndex clusters;
  CGImageRef image;
  id<MTLTexture> texture;
}
@end

@interface Painter : NSObject <CALayerDelegate> {
@public
  char mode;
  int scale;
  Step op;
  Row *cache[Rows];
  Sample *sample;
  id<MTLDevice> device;
  // Mode E stores the clipped viewport plus a margin as a circular array
  // of horizontal bands in one private GPU texture.
  id<MTLTexture> regions;
  int capacity, slots;
  id<MTLCommandQueue> queue;
  id<MTLRenderPipelineState> pipeline;
  dispatch_group_t pending;
  double metalSetup, shaders;
  int draws;
  BOOL stopped;
}
- (instancetype)initWithMode:(char)m;
- (void)prepare:(Step)step scale:(int)s sample:(Sample *)result;
- (void)drawCG:(CGContextRef)ctx;
- (void)stop;
@end
@interface Painter (Metal)
- (void)setupGPU;
- (void)uploadRow:(Row *)row context:(CGContextRef)ctx;
- (void)render:(id<MTLTexture>)output drawable:(id<CAMetalDrawable>)drawable;
@end
CGContextRef bitmap(int w, int h, int scale);
void verify(void);
extern _Atomic int liveRows, inFlight, livePainters;
