// Optional measurement object. Use the app's actual window and event loop.
@import AppKit;
@import QuartzCore;
#include "../desktop-city/check.h"
#include <time.h>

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

// The document loop sleeps in nextEventMatchingMask. Wake it after each command.
static void wake(void) {
  [NSApp postEvent:[NSEvent otherEventWithType:NSEventTypeApplicationDefined
                                      location:NSZeroPoint modifierFlags:0 timestamp:0
                                  windowNumber:0 context:nil subtype:0 data1:0 data2:0]
           atStart:YES];
}

static void fileRoundTrip(id controller, NSWindow *window, id editor) {
  id rows = [controller valueForKey:@"rows"];
  id renderer = [rows valueForKey:@"graphics"];
  CHECK([renderer valueForKeyPath:@"layer.contents"]);
  CHECK([[renderer valueForKey:@"completed"] unsignedIntegerValue] > 0);
  void (^openFile)(NSString *) = [rows valueForKey:@"openFile"];
  openFile(@"00.txt");
  wake();
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
    CHECK([[editor valueForKey:@"string"] isEqual:@"京都\n大阪"]);
    NSButton *button = [controller valueForKey:@"primary"];
    CHECK([button sendAction:button.action to:button.target]);
    CHECK([controller valueForKey:@"floating"]);
    [editor insertText:@"東京" replacementRange:NSMakeRange(0, 2)];
    CHECK([button sendAction:button.action to:button.target]);
    CHECK(![controller valueForKey:@"floating"] && window.documentEdited);
    NSMenuItem *save = [[NSMenuItem alloc] initWithTitle:@"保存" action:NULL keyEquivalent:@""];
    save.tag = 2;
    CHECK([NSApp sendAction:@selector(request:) to:controller from:save]);
    wake();
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
      CHECK(!window.documentEdited);
      CHECK([[NSString stringWithContentsOfFile:@"documents/00.txt" encoding:NSUTF8StringEncoding
                                         error:NULL] isEqual:@"東京\n大阪"]);
      completed = YES;
      [window performClose:nil];
      wake();
    });
  });
}

static void exercise(void) {
  BOOL memo = [NSApp.delegate isKindOfClass:NSClassFromString(@"NXDocumentWindow")];
  id app = NSApp.delegate;
  id controller = memo ? app : [[app valueForKey:@"screens"] firstObject];
  NSWindow *window = [controller valueForKey:@"window"];
  CHECK(window.visible);
  if (memo && ![[controller valueForKey:@"received"] integerValue]) {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
      exercise();
    });
    return;
  }
  display(window);
  printf("ready %llu\n", now());
  owner = controller;
  NSView *field = memo ? [controller valueForKey:@"editor"] : window.initialFirstResponder;
  CHECK(field && [window makeFirstResponder:field]);
  BOOL custom = [field isKindOfClass:NSClassFromString(@"NXEditorControl")];
  CHECK(custom == (getenv("EXPECT_CUSTOM") != NULL));
  if (custom) {
    layout = [field valueForKey:@"row"];
    graphics = [layout valueForKey:@"graphics"];
    CHECK(layout && graphics);
  }
  if (memo) {
    sidebar = [controller valueForKeyPath:@"rows.graphics"];
    CHECK(sidebar && [sidebar valueForKeyPath:@"layer.contents"]);
    directory = [controller valueForKey:@"directory"];
    CHECK(directory && [[[controller valueForKey:@"rows"] valueForKey:@"names"] count] == 48);
  }
  if (custom) {
    canvas = memo ? sidebar : [controller valueForKeyPath:@"canvas.graphics"];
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
      if (!memo)
        [(id)controller flush];
      display(window);
      uint64_t painted = now();
      CHECK([[field valueForKey:memo ? @"string" : @"stringValue"] isEqual:text]);
      if (memo)
        CHECK(window.documentEdited == (i % 2 == 0));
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
    fileRoundTrip(controller, window, editor);
    return;
  }
  completed = YES;
  [window performClose:nil];
  if (memo)
    wake();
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
