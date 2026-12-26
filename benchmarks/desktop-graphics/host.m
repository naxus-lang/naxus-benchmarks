#import "scene.h"

Shape shapes[Rows];
NSString *labels[Rows], *replacement;
Step steps[Frames];
static int rows, frames;

int nx_row(const char *text, int x, int y, int w, int h, int rgb) {
  CHECK(rows < Rows);
  labels[rows] = [[NSString alloc] initWithUTF8String:text];
  CHECK(labels[rows]);
  shapes[rows++] = (Shape){CGRectMake(x, y, w, h), rgb};
  return 0;
}
int nx_frame(int phase, int scroll, int width, int height, int edit) {
  CHECK(frames < Frames);
  steps[frames++] = (Step){phase, scroll, width, height, edit};
  return 0;
}

void windowTest(char mode, NSString *test);
int nx_run(const char *text) {
  @autoreleasepool {
    CHECK(rows == Rows && frames == Frames);
    replacement = [[NSString alloc] initWithUTF8String:text];
#ifdef NX_GRAPHICS_SDK
    verify();
#else
    NSDictionary *env = NSProcessInfo.processInfo.environment;
    NSString *test = env[@"NX_TEST"] ?: @"verify";
    if ([test isEqual:@"verify"])
      verify();
    else {
      NSString *m = env[@"NX_MODE"];
      CHECK((m.length == 1 &&
             [@[ @"A", @"B", @"C", @"D", @"E" ] containsObject:m]));
      windowTest([m characterAtIndex:0], test);
    }
#endif
    for (int i = 0; i < Rows; i++)
      labels[i] = nil;
    replacement = nil;
  }
  return 0;
}
