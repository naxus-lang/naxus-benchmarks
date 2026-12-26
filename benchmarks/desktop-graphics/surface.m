#import "surface.h"

_Atomic int liveSurfaces;

@implementation Backing
- (instancetype)initWithDevice:(id<MTLDevice>)device
                         width:(int)w
                        height:(int)h {
  if ((self = [super init])) {
    liveSurfaces++;
    size_t stride = IOSurfaceAlignProperty(kIOSurfaceBytesPerRow, w * 4);
    size_t size = IOSurfaceAlignProperty(kIOSurfaceAllocSize, stride * h);
    NSDictionary *properties = @{
      (id)kIOSurfaceWidth : @(w),
      (id)kIOSurfaceHeight : @(h),
      (id)kIOSurfaceBytesPerElement : @4,
      (id)kIOSurfaceBytesPerRow : @(stride),
      (id)kIOSurfaceAllocSize : @(size),
      (id)kIOSurfacePixelFormat : @((uint32_t)'BGRA')
    };
    surface = IOSurfaceCreate((__bridge CFDictionaryRef)properties);
    CHECK(surface);
    IOSurfaceSetValue(surface, kIOSurfaceColorSpace, kCGColorSpaceSRGB);
    MTLTextureDescriptor *d = [MTLTextureDescriptor
        texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                     width:w
                                    height:h
                                 mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    target = [device newTextureWithDescriptor:d iosurface:surface plane:0];
    CHECK(target && target.iosurface == surface);
  }
  return self;
}
- (void)dealloc {
  CFRelease(surface);
  liveSurfaces--;
}
@end

@implementation SurfacePool {
  Backing *front;
  NSMutableArray<Backing *> *spares;
}
- (instancetype)init {
  if ((self = [super init]))
    spares = [NSMutableArray array];
  return self;
}
- (Backing *)acquireWidth:(int)w
                   height:(int)h
                   device:(id<MTLDevice>)device
                   sample:(Sample *)r {
  CHECK(NSThread.isMainThread);
  double start = now();
  BOOL resized = front && (IOSurfaceGetWidth(front->surface) != (size_t)w ||
                           IOSurfaceGetHeight(front->surface) != (size_t)h);
  if (resized)
    [spares removeAllObjects];
  Backing *back = nil;
  for (Backing *candidate in spares.reverseObjectEnumerator) {
    if (!candidate->lastWrite.finished ||
        IOSurfaceIsInUse(candidate->surface)) {
      r->busy++;
      continue;
    }
    back = candidate;
    break;
  }
  if (back) {
    [spares removeObjectIdenticalTo:back];
    r->reused = 1;
  } else {
    back = [[Backing alloc] initWithDevice:device width:w height:h];
  }
  CHECK(back != front && !IOSurfaceIsInUse(back->surface));
  r->wait = now() - start;
  r->surfaceID = IOSurfaceGetID(back->surface);
  back->lastWrite = r;
  return back;
}
- (void)present:(Backing *)back on:(CALayer *)layer {
  CHECK(NSThread.isMainThread && back != front);
  Sample *r = back->lastWrite;
  size_t w = back->target.width, h = back->target.height;
  BOOL resized =
      front && (front->target.width != w || front->target.height != h);
  // The driver changes geometry and contents on the main thread in one
  // transaction. The command buffer has been scheduled at this point.
  CHECK(CGRectGetWidth(layer.bounds) * layer.contentsScale == w);
  CHECK(CGRectGetHeight(layer.bounds) * layer.contentsScale == h);
  layer.contents = (__bridge id)back->surface;
  CHECK(layer.contents == (__bridge id)back->surface);
  if (front && !resized)
    [spares addObject:front];
  front = back;
  // Bound references even if the compositor keeps old content for longer.
  if (spares.count > 3)
    [spares removeObjectAtIndex:0];
  r->surfaces = (int)spares.count + 1;
}
@end
