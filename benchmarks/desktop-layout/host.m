#import "rows.h"

typedef struct {
  int minimum, inset, gap, sidebar, detail, handle, small, large;
} Metrics;

@interface Divider : NSView
@property(copy) void (^move)(CGFloat);
@end
@implementation Divider
- (void)resetCursorRects {
  [self addCursorRect:self.bounds cursor:NSCursor.resizeLeftRightCursor];
}
- (void)mouseDragged:(NSEvent *)event {
  NSPoint p = [self.superview convertPoint:event.locationInWindow fromView:nil];
  if (self.move)
    self.move(round(p.x - NSWidth(self.frame) / 2));
}
- (void)drawRect:(NSRect)dirty {
  (void)dirty;
  [NSColor.separatorColor setFill];
  NSRectFill(NSInsetRect(self.bounds, NSWidth(self.bounds) / 2 - 1, 0));
}
@end

@interface Panel : NSView <NSWindowDelegate> {
  Metrics m;
  NSButton *group, *east, *west, *language;
  NSSegmentedControl *tabs;
  Divider *divider;
  NSTextView *editor;
  NSTextField *hint;
  NSScrollView *notes, *list;
  RowsView *rows;
  CGFloat preferred;
  BOOL english, expanded, osaka, manual, closed, placing;
}
- (void)open:(Metrics)metrics note:(NSString *)note manual:(BOOL)interactive;
- (void)exercise;
@end

@implementation Panel
- (BOOL)isFlipped {
  return YES;
}
- (NSButton *)button {
  NSButton *b = [NSButton buttonWithTitle:@""
                                   target:self
                                   action:@selector(change:)];
  b.bezelStyle = NSBezelStyleRounded;
  [self addSubview:b];
  return b;
}
- (void)open:(Metrics)metrics note:(NSString *)note manual:(BOOL)interactive {
  m = metrics;
  manual = interactive;
  preferred = 208;
  expanded = YES;
  group = [self button];
  east = [self button];
  west = [self button];
  language = [self button];
  tabs = [NSSegmentedControl
      segmentedControlWithLabels:@[ @"", @"" ]
                    trackingMode:NSSegmentSwitchTrackingSelectOne
                          target:self
                          action:@selector(change:)];
  tabs.selectedSegment = 0;
  [self addSubview:tabs];
  divider = [Divider new];
  __weak Panel *weak = self;
  divider.move = ^(CGFloat x) {
    [weak split:x];
  };
  [self addSubview:divider];
  hint = [NSTextField wrappingLabelWithString:@""];
  hint.font = [NSFont systemFontOfSize:13];
  [self addSubview:hint];
  notes = [NSTextView scrollableTextView];
  editor = (NSTextView *)notes.documentView;
  editor.richText = NO;
  editor.font = [NSFont systemFontOfSize:16];
  editor.textContainerInset = NSMakeSize(6, 6);
  editor.string = note;
  [self addSubview:notes];
  list = [NSScrollView new];
  list.hasVerticalScroller = YES;
  list.verticalScrollElasticity = NSScrollElasticityNone;
  rows = [[RowsView alloc] initWithFrame:NSMakeRect(0, 0, 1, 1)];
  list.documentView = rows;
  [self addSubview:list];
  list.contentView.postsBoundsChangedNotifications = YES;
  [NSNotificationCenter.defaultCenter
      addObserver:self
         selector:@selector(scrolled:)
             name:NSViewBoundsDidChangeNotification
           object:list.contentView];
  self.window.delegate = self;
  [self change:nil];
  [self.window makeFirstResponder:editor];
}
- (void)scrolled:(NSNotification *)n {
  (void)n;
  if (!placing && !closed)
    [rows refresh];
}
- (void)change:(id)sender {
  if (closed)
    return;
  if (sender == group)
    expanded = !expanded;
  if (sender == language)
    english = !english;
  if (sender == east || sender == west)
    osaka = sender == west;
  group.title = [NSString stringWithFormat:@"%@  %@", expanded ? @"▾" : @"▸",
                                           english ? @"Stations" : @"駅一覧"];
  east.hidden = west.hidden = !expanded;
  east.title = english ? @"Tokyo" : @"東京";
  west.title = english ? @"Osaka" : @"大阪";
  east.bezelColor = osaka ? nil : NSColor.controlAccentColor;
  west.bezelColor = osaka ? NSColor.controlAccentColor : nil;
  language.title = english ? @"日本語" : @"English";
  [tabs setLabel:english ? @"Departures" : @"出発" forSegment:0];
  [tabs setLabel:english ? @"Arrivals" : @"到着" forSegment:1];
  NSString *station = osaka ? west.title : east.title;
  NSString *direction = [tabs labelForSegment:tabs.selectedSegment];
  rows.prefix = [NSString stringWithFormat:@"%@    %@", station, direction];
  hint.stringValue = english ? @"Edit the travel note below. Drag the divider "
                               @"to resize the timetable."
                             : @"旅のメモを編集できます。仕切りをドラッグすると"
                               @"時刻表の幅が変わります。";
  rows.count = tabs.selectedSegment ? m.large : m.small;
  if (sender == tabs || sender == west || sender == east) {
    rows.selected = -1;
    [list.contentView scrollToPoint:NSZeroPoint];
  }
  [self place];
  if (manual)
    printf("lang=%s expanded=%d osaka=%d tab=%ld selected=%ld\n",
           english ? "en" : "ja", expanded, osaka, tabs.selectedSegment,
           rows.selected + 1);
}
- (CGFloat)limit:(CGFloat)x {
  return MAX(m.inset + m.sidebar,
             MIN(x, NSWidth(self.bounds) - m.inset - m.detail - m.handle));
}
- (void)split:(CGFloat)x {
  if (NSWidth(self.bounds) <= m.minimum)
    return;
  preferred = [self limit:x] - m.inset;
  if (manual)
    printf("split=%.0f\n", preferred);
  [self place];
}
- (void)resizeSubviewsWithOldSize:(NSSize)old {
  (void)old;
  if (rows)
    [self place];
}
- (void)windowDidChangeBackingProperties:(NSNotification *)notification {
  (void)notification;
  [self place];
}
- (void)place {
  if (closed || placing)
    return;
  placing = YES;
  CGFloat p = m.inset, g = m.gap, bottom = NSHeight(self.bounds) - p;
  CGFloat split = [self limit:p + preferred], x = split + m.handle,
          w = NSWidth(self.bounds) - x - p;
  divider.frame = NSMakeRect(split, p, m.handle, bottom - p);
  CGFloat h = MAX(30, ceil(group.fittingSize.height));
  group.frame = NSMakeRect(p, p, split - p, h);
  east.frame = NSMakeRect(p + g * 2, p + h + g, split - p - g * 2, h);
  west.frame = NSOffsetRect(east.frame, 0, h + g);
  language.frame = NSMakeRect(p, bottom - h, split - p, h);
  tabs.frame = NSMakeRect(x, p, w, h);
  CGFloat y = p + h + g;
  CGFloat lines =
      ceil([hint.cell cellSizeForBounds:NSMakeRect(0, 0, w, 1000)].height);
  hint.frame = NSMakeRect(x, y, w, lines);
  y += lines + g;
  notes.frame = NSMakeRect(x, y, w, 84);
  y = NSMaxY(notes.frame) + g;
  list.frame = NSMakeRect(x, y, w, bottom - y);
  [list tile];
  rows.frame = NSMakeRect(0, 0, list.contentSize.width, rows.count * RowHeight);
  [list tile];
  [rows setFrameSize:NSMakeSize(list.contentSize.width, NSHeight(rows.frame))];
  placing = NO;
  [rows refresh];
}
- (void)windowDidResize:(NSNotification *)notification {
  (void)notification;
  if (manual)
    printf("width=%.0f sidebar=%.0f\n", NSWidth(self.bounds),
           NSWidth(group.frame));
}
- (void)windowWillClose:(NSNotification *)n {
  (void)n;
  closed = YES;
  [NSNotificationCenter.defaultCenter removeObserver:self];
  divider.move = nil;
  for (NSControl *c in @[ group, east, west, language, tabs ])
    c.target = nil;
  [rows disconnect];
  self.window.delegate = nil;
  puts("windowWillClose");
  // Leave the close button's event tracking before stopping the application.
  dispatch_async(dispatch_get_main_queue(), ^{
    [NSApp stop:nil];
    [NSApp postEvent:[NSEvent otherEventWithType:NSEventTypeApplicationDefined
                                        location:NSZeroPoint
                                   modifierFlags:0
                                       timestamp:0
                                    windowNumber:0
                                         context:nil
                                         subtype:0
                                           data1:0
                                           data2:0]
             atStart:YES];
  });
}
#include "exercise.h"
@end

int nx_layout(int minimum, int inset, int gap, int sidebar, int detail,
              int handle, int small, int large, const char *note) {
  @autoreleasepool {
    BOOL manual =
        [NSProcessInfo.processInfo.environment[@"NX_MANUAL"] isEqual:@"1"];
    setvbuf(stdout, NULL, _IOLBF, 0);
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:manual ? NSApplicationActivationPolicyRegular
                                      : NSApplicationActivationPolicyAccessory];
    [NSApp finishLaunching];
    for (int i = 0; i < (manual ? 1 : 2); i++) {
      __weak Panel *released;
      @autoreleasepool {
        NSWindow *window =
            [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 800, 540)
                                        styleMask:NSWindowStyleMaskTitled |
                                                  NSWindowStyleMaskClosable |
                                                  NSWindowStyleMaskResizable
                                          backing:NSBackingStoreBuffered
                                            defer:NO];
        window.releasedWhenClosed = NO;
        window.contentMinSize = NSMakeSize(minimum, 390);
        window.title = @"M31.4  ·  旅のメモ  /  Travel notes";
        Panel *panel = [[Panel alloc] initWithFrame:window.contentView.bounds];
        released = panel;
        window.contentView = panel;
        [panel open:(Metrics){minimum, inset, gap, sidebar, detail, handle,
                              small, large}
               note:@(note)
             manual:manual];
        if (manual) {
          [window center];
          [window makeKeyAndOrderFront:nil];
          [NSApp activateIgnoringOtherApps:YES];
        } else {
          [panel exercise];
          dispatch_async(dispatch_get_main_queue(), ^{
            [window performClose:nil];
          });
        }
        [NSApp run];
        CHECK(!window.visible && !window.delegate);
        window.contentView = nil;
      }
      CHECK(!released && liveSurfaces == 0);
    }
    puts("PASS closed");
  }
  return 0;
}
