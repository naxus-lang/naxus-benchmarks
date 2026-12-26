#import "observe.h"
#import "scene.h"
#include <simd/simd.h>

_Atomic int inFlight;
typedef struct {
  vector_float4 box, color;
  vector_float2 size;
} Quad;
static NSString *source =
    @"#include <metal_stdlib>\n"
     "using namespace metal;\n"
     "struct Q { float4 box, color; float2 size; };\n"
     "struct V { float4 pos [[position]]; float2 uv; };\n"
     "vertex V vs(uint i [[vertex_id]], constant Q &q [[buffer(0)]]) {\n"
     "  float2 uv=float2(i&1,i>>1);\n"
     "  float2 p=(q.box.xy+uv*q.box.zw)/q.size;\n"
     "  return {float4(p.x*2-1,1-p.y*2,0,1),uv}; }\n"
     "fragment float4 fs(V v [[stage_in]],constant Q &q "
     "[[buffer(0)]],texture2d<float> img [[texture(0)]]) {\n"
     "  constexpr sampler s(coord::normalized, filter::nearest);\n"
     "  return q.color.a>0 ? q.color : img.sample(s,v.uv); }\n";

static void quad(id<MTLRenderCommandEncoder> enc, Quad q) {
  [enc setVertexBytes:&q length:sizeof(q) atIndex:0];
  [enc setFragmentBytes:&q length:sizeof(q) atIndex:0];
  [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip
          vertexStart:0
          vertexCount:4];
}
static void drawRow(id<MTLRenderCommandEncoder> enc, id<MTLTexture> texture,
                    int i, int top, int width, vector_float2 size) {
  Shape a = shapes[i];
  int rgb = a.rgb;
  [enc setFragmentTexture:texture atIndex:0];
  Quad q = {
      {a.box.origin.x, top + RowHeight - CGRectGetMaxY(a.box), a.box.size.width,
       a.box.size.height},
      {(rgb >> 16) / 255.f, ((rgb >> 8) & 255) / 255.f, (rgb & 255) / 255.f, 1},
      size};
  quad(enc, q);
  quad(enc, (Quad){{0, top, width, RowHeight}, {0, 0, 0, 0}, size});
}

@implementation Painter (Metal)
- (void)setupGPU {
  double start = now();
  device = MTLCreateSystemDefaultDevice();
  queue = [device newCommandQueue];
  CHECK(queue);
  double before = now();
  NSError *error = nil;
  id<MTLLibrary> lib = [device newLibraryWithSource:source
                                            options:nil
                                              error:&error];
  if (!lib)
    NSLog(@"%@", error);
  CHECK(lib);
  MTLRenderPipelineDescriptor *desc = [MTLRenderPipelineDescriptor new];
  desc.vertexFunction = [lib newFunctionWithName:@"vs"];
  desc.fragmentFunction = [lib newFunctionWithName:@"fs"];
  MTLRenderPipelineColorAttachmentDescriptor *c = desc.colorAttachments[0];
  c.pixelFormat = MTLPixelFormatBGRA8Unorm;
  c.blendingEnabled = YES;
  c.sourceRGBBlendFactor = c.sourceAlphaBlendFactor = MTLBlendFactorOne;
  c.destinationRGBBlendFactor = c.destinationAlphaBlendFactor =
      MTLBlendFactorOneMinusSourceAlpha;
  pipeline = [device newRenderPipelineStateWithDescriptor:desc error:&error];
  if (!pipeline)
    NSLog(@"%@", error);
  CHECK(pipeline);
  shaders = now() - before;
  metalSetup = now() - start;
}
- (void)uploadRow:(Row *)r context:(CGContextRef)c {
  double start = now();
  int w = op.width * scale, h = RowHeight * scale;
  MTLTextureDescriptor *d = [MTLTextureDescriptor
      texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                   width:w
                                  height:h
                               mipmapped:NO];
  d.storageMode = MTLStorageModeShared;
  d.usage = MTLTextureUsageShaderRead;
  r->texture = [device newTextureWithDescriptor:d];
  CHECK(r->texture);
  [r->texture replaceRegion:MTLRegionMake2D(0, 0, w, h)
                mipmapLevel:0
                  withBytes:CGBitmapContextGetData(c)
                bytesPerRow:w * 4];
  sample->bytes += w * h * 4;
  sample->upload += now() - start;
}
// The same serial Metal queue writes and then samples a hazard-tracked
// texture. A newly uploaded row is a pending patch. The retained object
// after encoding is its rasterized band, not the source text texture.
- (void)patchRegions:(id<MTLCommandBuffer>)cmd {
  CHECK(capacity >= op.width && slots > sample->last - sample->first);
  int height = slots * RowHeight;
  sample->storeBytes = capacity * height * scale * scale * 4;
  if (!sample->built) {
    CHECK(regions);
    return;
  }
  BOOL fresh = !regions;
  if (fresh) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor
        texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                     width:capacity * scale
                                    height:height * scale
                                 mipmapped:NO];
    d.storageMode = MTLStorageModePrivate;
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    regions = [device newTextureWithDescriptor:d];
    CHECK(regions && sample->built == sample->last - sample->first + 1);
  }
  MTLRenderPassDescriptor *pass =
      [MTLRenderPassDescriptor renderPassDescriptor];
  pass.colorAttachments[0].texture = regions;
  pass.colorAttachments[0].loadAction =
      fresh ? MTLLoadActionClear : MTLLoadActionLoad;
  pass.colorAttachments[0].clearColor = MTLClearColorMake(1, 1, 1, 1);
  pass.colorAttachments[0].storeAction = MTLStoreActionStore;
  id<MTLRenderCommandEncoder> enc =
      [cmd renderCommandEncoderWithDescriptor:pass];
  CHECK(enc);
  [enc setRenderPipelineState:pipeline];
  vector_float2 size = {capacity, height};
  for (int i = sample->first; i <= sample->last; i++) {
    Row *row = cache[i];
    if (!row->texture)
      continue;
    int y = (i % slots) * RowHeight;
    if (!fresh) {
      [enc setFragmentTexture:row->texture atIndex:0];
      quad(enc, (Quad){{0, y, capacity, RowHeight}, {1, 1, 1, 1}, size});
    }
    drawRow(enc, row->texture, i, y, op.width, size);
    row->texture = nil;
    sample->patched++;
  }
  [enc endEncoding];
  CHECK(sample->patched == sample->built);
}
- (void)render:(id<MTLTexture>)output drawable:(id<CAMetalDrawable>)drawable {
  CHECK(!stopped && output.width == (NSUInteger)op.width * scale &&
        output.height == (NSUInteger)op.height * scale);
  draws++;
  // Default retained references keep textures alive across eviction and resize.
  id<MTLCommandBuffer> cmd = [queue commandBuffer];
  if (mode == 'E')
    [self patchRegions:cmd];
  MTLRenderPassDescriptor *p = [MTLRenderPassDescriptor renderPassDescriptor];
  p.colorAttachments[0].texture = output;
  p.colorAttachments[0].loadAction = MTLLoadActionClear;
  p.colorAttachments[0].storeAction = MTLStoreActionStore;
  p.colorAttachments[0].clearColor = MTLClearColorMake(1, 1, 1, 1);
  id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:p];
  CHECK(enc);
  [enc setRenderPipelineState:pipeline];
  vector_float2 size = {op.width, op.height};
  if (mode == 'E') {
    // Sample the visible strip, wrapping at the bottom of the backing texture.
    // Clipping happens at the destination without stretching the source.
    [enc setFragmentTexture:regions atIndex:0];
    int height = slots * RowHeight;
    for (int y = -(op.scroll % height); y < op.height; y += height) {
      quad(enc, (Quad){{0, y, capacity, height}, {0, 0, 0, 0}, size});
      sample->pieces++;
    }
    CHECK(sample->pieces <= 2);
  } else {
    for (int i = sample->first; i <= sample->last; i++)
      drawRow(enc, cache[i]->texture, i, i * RowHeight - op.scroll, op.width,
              size);
  }
#ifdef NX_OBSERVE
  for (int k = 0; k < Cells; k++) {
    int rgb = marker(k, draws - 1);
    quad(enc, (Quad){{Left, Top + k * Cell, Cell, Cell},
                     {(rgb >> 16) / 255.f, ((rgb >> 8) & 255) / 255.f,
                      (rgb & 255) / 255.f, 1},
                     {op.width, op.height}});
  }
#endif
  [enc endEncoding];
  Sample *record = sample;
  if (drawable) {
    [drawable addPresentedHandler:^(id<MTLDrawable> d) {
      record.presented = d.presentedTime * 1000;
      record.notified = YES;
    }];
    [cmd presentDrawable:drawable];
  }
  dispatch_group_t group = pending;
  dispatch_group_enter(group);
  inFlight++;
  [cmd addCompletedHandler:^(id<MTLCommandBuffer> buffer) {
    CHECK(buffer.status == MTLCommandBufferStatusCompleted);
    record->gpuStart = buffer.GPUStartTime * 1000;
    record->gpuEnd = buffer.GPUEndTime * 1000;
    record->completed = now();
    record.finished = YES;
    inFlight--;
    dispatch_group_leave(group);
  }];
  [cmd commit];
  if (record->surfaceID) {
    double before = now();
    [cmd waitUntilScheduled];
    record->scheduling = now() - before;
  } else if (!drawable) {
    [cmd waitUntilCompleted];
  }
}
@end
