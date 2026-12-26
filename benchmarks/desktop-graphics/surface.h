#import "scene.h"
@import IOSurface;

@interface Backing : NSObject {
@public
  IOSurfaceRef surface;
  id<MTLTexture> target;
  Sample *lastWrite;
}
- (instancetype)initWithDevice:(id<MTLDevice>)device width:(int)w height:(int)h;
@end

@interface SurfacePool : NSObject
- (Backing *)acquireWidth:(int)w
                   height:(int)h
                   device:(id<MTLDevice>)device
                   sample:(Sample *)sample;
- (void)present:(Backing *)back on:(CALayer *)layer;
@end
extern _Atomic int liveSurfaces;
