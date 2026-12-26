#import "observe.h"
@import ScreenCaptureKit;
@import CoreMedia;
@import CoreVideo;
#include <mach/mach_time.h>

// Decode the 9-bit frame index and its complement between two colored guards.
// Locate the guards on each frame because the capture can rescale on resize.
static int decode(CVPixelBufferRef image) {
  int w = (int)CVPixelBufferGetWidth(image),
      h = (int)CVPixelBufferGetHeight(image);
  size_t stride = CVPixelBufferGetBytesPerRow(image);
  const unsigned char *base = CVPixelBufferGetBaseAddress(image);
  for (int x = 0; x < MIN(w, 192); x += 2) {
    int top = -1, bottom = -1;
    for (int y = 0; y < h; y += 2) {
      const unsigned char *p = base + y * stride + x * 4;
      if (p[0] < 150)
        continue;
      if (p[1] < 135 && p[2] > 165 && top < 0)
        top = y;
      if (p[1] > 165 && p[2] < 135)
        bottom = y;
    }
    if (top < 0 || bottom - top < 80)
      continue;
    int value = 0;
    BOOL valid = YES;
    for (int k = 1; k <= 18; k++) {
      int y = top + (int)((bottom + 1 - top) * (k + .5) / Cells);
      int color = base[y * stride + x * 4 + 1];
      if (color > 50 && color < 205)
        valid = NO;
      value |= (color > 127) << (k - 1);
    }
    int n = value & 511;
    if (valid && (value >> 9) == (511 ^ n) && n < Frames)
      return n;
  }
  return -1;
}
static CGFloat titleHeight;
@interface Reader : NSObject <SCStreamOutput>
@end
@implementation Reader
- (void)stream:(SCStream *)stream
    didOutputSampleBuffer:(CMSampleBufferRef)buffer
                   ofType:(SCStreamOutputType)type {
  @autoreleasepool {
    CHECK(type == SCStreamOutputTypeScreen);
    NSArray *list = (__bridge NSArray *)CMSampleBufferGetSampleAttachmentsArray(
        buffer, false);
    NSDictionary *meta = list.firstObject;
    NSNumber *status = meta[SCStreamFrameInfoStatus];
    NSNumber *stamp = meta[SCStreamFrameInfoDisplayTime];
    CVPixelBufferRef pixels = CMSampleBufferGetImageBuffer(buffer);
    if (!status || !pixels ||
        !(status.integerValue == SCFrameStatusComplete ||
          status.integerValue == SCFrameStatusStarted))
      return;
    CHECK(CVPixelBufferGetPixelFormatType(pixels) == kCVPixelFormatType_32BGRA);
    CHECK(CVPixelBufferLockBaseAddress(pixels, kCVPixelBufferLock_ReadOnly) ==
          kCVReturnSuccess);
    int n = decode(pixels);
    CVPixelBufferUnlockBaseAddress(pixels, kCVPixelBufferLock_ReadOnly);
    mach_timebase_info_data_t timebase;
    mach_timebase_info(&timebase);
    double ms = (double)stamp.unsignedLongLongValue * timebase.numer /
                timebase.denom / 1e6;
    fprintf(stderr, "OBS %d %.6f\n", n, ms);
    CGRect rect;
    NSDictionary *bounds = meta[SCStreamFrameInfoContentRect];
    if (n >= 0 && bounds &&
        CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)bounds,
                                               &rect)) {
      fprintf(stderr, "SIZE %d %.6f %.3f %.3f\n", n, ms, rect.size.width,
              rect.size.height - titleHeight);
    }
  }
}
@end

static Reader *reader;
static SCStream *stream;
static dispatch_queue_t serial;
static void waitDone(dispatch_semaphore_t done) {
  double until = now() + 5000;
  while (dispatch_semaphore_wait(done, DISPATCH_TIME_NOW)) {
    CHECK(now() < until);
    [NSRunLoop.mainRunLoop
        runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.005]];
  }
}
void beginObservation(NSWindow *window) {
  titleHeight =
      window.frame.size.height - window.contentView.bounds.size.height;
  CGWindowID own = (CGWindowID)window.windowNumber;
  __block SCWindow *win = nil;
  dispatch_semaphore_t done = dispatch_semaphore_create(0);
  [SCShareableContent getCurrentProcessShareableContentWithCompletionHandler:^(
                          SCShareableContent *content, NSError *error) {
    if (error)
      NSLog(@"%@", error);
    for (SCWindow *candidate in content.windows) {
      if (candidate.windowID == own &&
          candidate.owningApplication.processID ==
              NSProcessInfo.processInfo.processIdentifier) {
        win = candidate;
        break;
      }
    }
    dispatch_semaphore_signal(done);
  }];
  waitDone(done);
  CHECK(win);
  SCContentFilter *filter =
      [[SCContentFilter alloc] initWithDesktopIndependentWindow:win];
  SCStreamConfiguration *config = [SCStreamConfiguration new];
  config.ignoreShadowsSingleWindow = YES;
  config.width = 1440;
  config.height = 1000;
  config.minimumFrameInterval = kCMTimeZero;
  config.pixelFormat = kCVPixelFormatType_32BGRA;
  config.showsCursor = NO;
  config.capturesAudio = NO;
  stream = [[SCStream alloc] initWithFilter:filter
                              configuration:config
                                   delegate:nil];
  reader = [Reader new];
  serial = dispatch_queue_create("m312.own-window", DISPATCH_QUEUE_SERIAL);
  NSError *err = nil;
  BOOL added = [stream addStreamOutput:reader
                                  type:SCStreamOutputTypeScreen
                    sampleHandlerQueue:serial
                                 error:&err];
  CHECK(added);
  [stream startCaptureWithCompletionHandler:^(NSError *error) {
    if (error)
      NSLog(@"%@", error);
    CHECK(!error);
    dispatch_semaphore_signal(done);
  }];
  waitDone(done);
}
void endObservation(void) {
  dispatch_semaphore_t done = dispatch_semaphore_create(0);
  [stream stopCaptureWithCompletionHandler:^(NSError *error) {
    CHECK(!error);
    dispatch_semaphore_signal(done);
  }];
  waitDone(done);
  NSError *err = nil;
  CHECK([stream removeStreamOutput:reader
                              type:SCStreamOutputTypeScreen
                             error:&err]);
  dispatch_sync(serial, ^{
                });
  stream = nil;
  reader = nil;
  serial = nil;
}
