// A separate build. The timing executable does not link ScreenCaptureKit.
#ifdef NX_OBSERVE
#import "scene.h"
void beginObservation(NSWindow *window);
void endObservation(void);
// The shapes end at x=31 and the text starts at x=40.
enum { Cells = 20, Cell = 6, Left = 32, Top = 56 };
static inline int marker(int cell, int frame) {
  if (cell == 0)
    return 0xff00ff;
  if (cell == Cells - 1)
    return 0x00ffff;
  int bit = (frame >> ((cell - 1) % 9)) & 1;
  return bit ^ (cell > 9) ? 0xffffff : 0x000000;
}
#endif
