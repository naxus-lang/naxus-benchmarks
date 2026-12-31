// Optional measurement object. Use the app's actual window and event loop.
@import AppKit;
@import QuartzCore;
#include "editor.h"
#include <time.h>
#include <unistd.h>

static __weak id owner, layout, graphics, directory;
static __weak id sidebar, canvas, bands;
static BOOL completed;

static void released(void) {
  fprintf(stderr, "remaining owner=%d layout=%d graphics=%d directory=%d\n",
          owner != nil, layout != nil, graphics != nil, directory != nil);
  fprintf(stderr, "remaining sidebar=%d canvas=%d bands=%d\n", sidebar != nil, canvas != nil, bands != nil);
  if (!completed || owner || layout || graphics || directory || sidebar || canvas || bands)
    _Exit(1);
}

static uint64_t now(void) { return getenv("NX_MEASURE") ? clock_gettime_nsec_np(CLOCK_UPTIME_RAW) : 0; }

static void display(NSWindow *window) {
  [window displayIfNeeded];
  [CATransaction flush];
}

static void fileRoundTrip(id controller, NSWindow *window) {
  click(controller, @"次へ");
  CHECK(part(controller, 5, @"04.txt") && !part(controller, 5, @"00.txt"));
  click(controller, @"前へ");
  click(controller, @"00.txt");
  id item = part(controller, 4, nil);
  CHECK([[item valueForKeyPath:@"control.stringValue"] isEqual:@"京都\n大阪"]);
  id editor = moveEditor(item, window);
  [editor insertText:@"東京" replacementRange:NSMakeRange(0, 2)];
  flushScreen(controller);
  NSControl *joined = moveEditor(item, window);
  CHECK([joined.stringValue isEqual:@"東京\n大阪"]);
  statusIs(controller, @"未保存");
  click(controller, @"保存");
  statusIs(controller, @"保存しました");
  CHECK([[NSString stringWithContentsOfFile:@"documents/00.txt" encoding:NSUTF8StringEncoding
                                     error:NULL] isEqual:@"東京\n大阪"]);
  completed = YES;
  [window performClose:nil];
}

static void exercise(void) {
  BOOL memo = getenv("EXPECT_MEMO") != NULL;
  id controller = screen();
  NSWindow *window = [controller valueForKey:@"window"];
  CHECK(window.visible);
  if (memo && !part(controller, 5, @"00.txt")) {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
      exercise();
    });
    return;
  }
  display(window);
  printf("ready %llu\n", now());
  if (!getenv("NX_MEASURE"))
    printf("verified pid=%d window=%ld\n", getpid(), (long)window.windowNumber);
  owner = controller;
  NSView *field = memo ? [part(controller, 4, nil) valueForKey:@"control"] : window.initialFirstResponder;
  CHECK(field && [window makeFirstResponder:field]);
  BOOL custom = [field isKindOfClass:NSClassFromString(@"NXEditorControl")];
  CHECK(custom == (getenv("EXPECT_CUSTOM") != NULL));
  if (custom) {
    layout = [field valueForKey:@"row"];
    graphics = [layout valueForKey:@"graphics"];
    CHECK(layout && graphics);
  }
  if (memo) {
    NSArray *watches = [controller valueForKey:@"directories"];
    CHECK(watches.count == 1);
    directory = [watches.firstObject valueForKey:@"directory"];
    CHECK(directory && [[watches.firstObject valueForKey:@"last"] count] == 48);
    sidebar = [part(controller, 5, @"00.txt") valueForKey:@"control"];
    CHECK(sidebar && part(controller, 5, @"03.txt") && !part(controller, 5, @"04.txt"));
  }
  if (custom) {
    canvas = [controller valueForKeyPath:@"canvas.graphics"];
    CHECK([canvas valueForKeyPath:@"layer.contents"]);
    CHECK([[canvas valueForKey:@"completed"] unsignedIntegerValue] > 0);
    bands = [canvas valueForKey:@"retainedBands"];
    CHECK(canvas && bands);
  }
  id<NSTextInputClient> editor = (id)window.firstResponder;
  CHECK([editor conformsToProtocol:@protocol(NSTextInputClient)]);
  for (int i = 0; i < 22; i++) {
    @autoreleasepool {
      NSString *text = i % 2 ? @"" : (memo ? @"京都\n大阪" : @"京");
      NSRange range = NSMakeRange(0, i % 2 ? (memo ? 5 : 1) : 0);
      uint64_t start = now();
      [editor insertText:text replacementRange:range];
      uint64_t input = now();
      flushScreen(controller);
      display(window);
      uint64_t painted = now();
      CHECK([[field valueForKey:@"stringValue"] isEqual:text]);
      if (memo)
        statusIs(controller, i % 2 ? @"変更なし" : @"未保存");
      if (i >= 2)
        printf("edit %llu %llu\n", input - start, painted - start);
    }
  }
  if (custom) {
    CHECK([[graphics valueForKey:@"submitted"] unsignedIntegerValue] >= 22);
    CHECK([[graphics valueForKey:@"submitted"] isEqual:[graphics valueForKey:@"completed"]]);
  }
  if (getenv("NX_MEASURE")) {
    NSSize size = window.contentView.bounds.size;
    for (int i = 0; i < 12; ++i) {
      uint64_t start = now();
      [window setContentSize:NSMakeSize(size.width + (i % 2 ? 0 : 20), size.height)];
      [window.contentView layoutSubtreeIfNeeded];
      display(window);
      uint64_t drawn = now();
      if (i >= 2)
        printf("resize %llu\n", drawn - start);
    }
  }
  if (memo && !getenv("NX_MEASURE")) {
    fileRoundTrip(controller, window);
    return;
  }
  completed = YES;
  [window performClose:nil];
}

@interface SDKObservation : NSObject
@end
@implementation SDKObservation
+ (void)load {
  @autoreleasepool {
    atexit(released);
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification object:nil queue:nil
        usingBlock:^(NSNotification *note) {
          (void)note;
          dispatch_async(dispatch_get_main_queue(), ^{ exercise(); });
        }];
  }
}
@end
