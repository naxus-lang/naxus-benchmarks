@import AppKit;
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>

// Single-window experiment. AppKit and the borrowed callback frame are
// main-only.
enum Event { Input = 1, Resize, Focus, Complete, Close, Quit, Resolve };
enum Decision { Deny = 10, Defer, Accept };
extern int probe_event(void);
static int kind;
static NSString *scenario;
static const char *payload;
int probe_kind(void) { return kind; }
const char *probe_case(void) { return scenario.UTF8String; }
const char *probe_text(void) { return payload; }

static __weak NSWindow *window;
static __weak NSTextField *first;
static __weak NSTextField *second;
static NSHashTable *fields, *windows;
// The comparison harness checks the detached count against AppKit alone.
static BOOL invalid;
static NSUInteger inspectFields(void) {
  NSArray<NSTextField *> *live = fields.allObjects;
  for (NSTextField *f in live) {
    if (f.stringValue.length || f.window || f.superview || f.delegate ||
        f.target || f.action || f.currentEditor || f.nextKeyView)
      invalid = YES;
  }
  return live.count;
}

static atomic_bool cancel;
static atomic_ulong progress;
static unsigned long result;
static void compute(double seconds) {
  double end = NSProcessInfo.processInfo.systemUptime + seconds;
  unsigned long x = 1;
  do {
    for (int i = 0; i < 50000; ++i)
      x = x * 1664525 + 1013904223;
    atomic_fetch_add(&progress, 1);
  } while (!atomic_load(&cancel) &&
           NSProcessInfo.processInfo.systemUptime < end);
  result = x;
}
static int notify(int event, NSString *value) {
  if (!NSThread.isMainThread || kind)
    abort();
  kind = event;
  payload = value.UTF8String;
  printf("event=%d progress=%lu\n", event, atomic_load(&progress));
  int decision = probe_event();
  if (event < Close && decision)
    abort();
  payload = NULL;
  kind = 0;
  return decision;
}

static void wake(void) {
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
}

// Report focus separately from the first edit (Tab alone is sufficient).
@interface ProbeWindow : NSWindow
@property(weak) NSTextField *top, *bottom;
@property int lastFocus;
@property BOOL closing;
@end
@implementation ProbeWindow
- (BOOL)makeFirstResponder:(NSResponder *)responder {
  BOOL ok = [super makeFirstResponder:responder];
  if (ok && !self.closing && self.delegate && self.firstResponder) {
    int current = self.top.currentEditor == self.firstResponder      ? 1
                  : self.bottom.currentEditor == self.firstResponder ? 2
                                                                     : 0;
    if (current && current != self.lastFocus)
      notify(Focus, current == 1 ? @"first" : @"second");
    if (current)
      self.lastFocus = current;
  }
  return ok;
}
@end

@interface Probe
    : NSObject <NSApplicationDelegate, NSWindowDelegate, NSTextFieldDelegate>
@property(strong) ProbeWindow *window;
@property(strong) NSTextField *first, *second;
@property BOOL pending, closing, finished, manual;
@property int cycle;
@property(copy) NSString *scenario;
@end

@implementation Probe
- (void)controlTextDidChange:(NSNotification *)n {
  if (!self.closing && (n.object == self.first || n.object == self.second))
    notify(Input, [n.object stringValue]);
}
- (void)windowDidResize:(NSNotification *)n {
  if (!self.closing && n.object == self.window)
    notify(Resize, nil);
}
- (void)finish {
  if (!self.closing || !self.finished)
    return;
  self.first.delegate = nil;
  self.second.delegate = nil;
  self.window.delegate = nil;
  // Only after acceptance. Do not erase text on a denied or pending close.
  NSText *editor = [self.window fieldEditor:NO forObject:nil];
  [self.window makeFirstResponder:nil];
  [self.window endEditingFor:nil];
  self.first.stringValue = @"";
  self.second.stringValue = @"";
  editor.string = @"";
  [editor.undoManager removeAllActions];
  [self.window.undoManager removeAllActions];
  BOOL empty = !self.first.stringValue.length && !self.second.stringValue.length &&
               !editor.string.length;
  printf("cleared=%d\n", empty);
  if (!empty) invalid = YES;
  [self.window orderOut:nil];

  self.first.nextKeyView = nil;
  self.second.nextKeyView = nil;
  self.window.initialFirstResponder = nil;

  [self.first removeFromSuperview];
  [self.second removeFromSuperview];
  window = self.window;
  first = self.first;
  second = self.second;
  [self.window close];
  printf("closed=%d\n", !self.window.visible);
  self.window = nil;
  self.first = nil;
  self.second = nil;
  dispatch_after(
      dispatch_time(DISPATCH_TIME_NOW, 150 * NSEC_PER_MSEC),
      dispatch_get_main_queue(), ^{
        @autoreleasepool {
          NSUInteger older = 0;
          for (NSTextField *f in fields.allObjects)
            if (f != first && f != second)
              ++older;
          NSUInteger live = inspectFields();
          if (live > 1 || windows.allObjects.count) invalid = YES;
          printf("cycle=%d live_windows=%lu live_fields=%lu older=%lu\n",
                 self.cycle, windows.allObjects.count, live,
                 older);
        }
        if ([self.scenario isEqual:@"repeat"] && self.cycle < 15) {
          [self start];
          return;
        }
        [NSApp stop:nil];
        wake();
      });
}
- (void)apply:(int)decision {
  self.pending = NO;
  if (decision == Deny)
    return;
  if (decision != Accept)
    abort();
  self.closing = YES;
  self.window.closing = YES;
  printf("closing busy=%d\n", !self.finished);
  atomic_store(&cancel, true);
  if (self.finished)
    dispatch_async(dispatch_get_main_queue(), ^{
      [self finish];
    });
}
- (void)request:(int)event {
  if (self.pending || self.closing) {
    puts("duplicate ignored");
    return;
  }
  self.pending = YES;

  int answer = notify(event, nil);
  if (answer == Defer) {
    dispatch_async(dispatch_get_main_queue(), ^{
      [self apply:notify(Resolve, nil)];
    });
  } else
    [self apply:answer];
}
- (BOOL)windowShouldClose:(NSWindow *)sender {
  [self request:Close];
  return NO;
}
- (NSApplicationTerminateReply)applicationShouldTerminate:
    (NSApplication *)sender {
  [self request:Quit];
  // Keep control of cleanup and allow run to return to the SDK entry.
  return NSTerminateCancel;
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
  NSMenu *bar = [NSMenu new];
  NSMenuItem *item = [bar addItemWithTitle:@"" action:NULL keyEquivalent:@""];
  item.submenu = [NSMenu new];
  [item.submenu addItemWithTitle:@"Quit"
                          action:@selector(terminate:)
                   keyEquivalent:@"q"];
  [item.submenu addItemWithTitle:@"Close"
                          action:@selector(performClose:)
                   keyEquivalent:@"w"];
  NSApp.mainMenu = bar;
  fields = [NSHashTable weakObjectsHashTable];
  windows = [NSHashTable weakObjectsHashTable];
  [self start];
}
- (void)start {
  self.cycle++;
  self.finished = self.closing = NO;
  atomic_store(&progress, 0);
  atomic_store(&cancel, false);
  self.window = [[ProbeWindow alloc]
      initWithContentRect:NSMakeRect(100, 200, 460, 160)
                styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                          NSWindowStyleMaskResizable
                  backing:NSBackingStoreBuffered
                    defer:NO];
  self.window.releasedWhenClosed = NO;
  self.window.title = @"Naxus M31.1";
  self.window.delegate = self;
  self.first = [[NSTextField alloc] initWithFrame:NSMakeRect(24, 98, 390, 28)];
  self.second = [[NSTextField alloc] initWithFrame:NSMakeRect(24, 40, 390, 28)];
  self.window.top = self.first;
  self.window.bottom = self.second;
  self.first.nextKeyView = self.second;
  self.second.nextKeyView = self.first;
  for (NSTextField *f in @[ self.first, self.second ]) {
    f.delegate = self;
    [fields addObject:f];
    [self.window.contentView addSubview:f];
  }
  [windows addObject:self.window];
  if (self.manual)
    [self.window makeKeyAndOrderFront:nil];
  else
    [self.window orderBack:nil];
  [self.window makeFirstResponder:self.first];
  if (self.manual)
    [NSApp activate];
  [self.window display];
  printf("visible=%d\n", self.window.visible);
  double seconds = self.manual ? 45 : 0.65;
  dispatch_group_t group = dispatch_group_create();
  dispatch_group_async(group, dispatch_get_global_queue(QOS_CLASS_UTILITY, 0),
                       ^{
                         @autoreleasepool {
                           compute(seconds);
                         }
                       });
  dispatch_group_notify(group, dispatch_get_main_queue(), ^{
    self.finished = YES;
    printf("worker stopped progress=%lu result=%lu\n", atomic_load(&progress),
           result);
    if (!self.closing) {
      notify(Complete, nil);
      self.window.title = @"Naxus M31.1 (Complete)";
      if (!self.manual) {
        scenario = @"done";
        [self.window performClose:nil];
      }
    } else {
      puts("completion suppressed");
      [self finish];
    }
  });
  if (!self.manual)
    [self exercise];
}
#include "exercise.inc"
@end

int probe_run(void) {
  setbuf(stdout, NULL);
  __weak Probe *owner;

  @autoreleasepool {
    [NSApplication sharedApplication];
    Probe *probe = [Probe new];
    owner = probe;
    probe.scenario =
        NSProcessInfo.processInfo.environment[@"M31_CASE"] ?: @"manual";
    probe.manual = [probe.scenario isEqual:@"manual"];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    scenario = probe.scenario;
    NSApp.delegate = probe;
    [NSApp run];
    if (!probe.finished || !probe.closing || probe.pending)
      return 1;

    NSApp.delegate = nil;
    scenario = nil;
  }
  printf("released owner=%d window=%d first=%d second=%d\n", !owner, !window,
         !first, !second);
  @autoreleasepool {
    NSUInteger live = inspectFields();
    printf("end fields=%lu invalid=%d\n", live, invalid);
    if (owner || window || windows.allObjects.count || invalid || kind || payload || live > 1)
      return 1;
    return live ? 2 : 0;
  }
}
