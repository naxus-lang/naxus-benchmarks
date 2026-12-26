// No SDK headers, generated code, or search logic. Keep an anchor window open
// while repeating the same immediate edit/close sequence as probe.m.
@import AppKit;
@interface Control : NSObject <NSApplicationDelegate, NSTextFieldDelegate>
@property(strong) NSWindow *anchor;
@property(strong) NSHashTable *fields, *windows;
@property NSInteger cycle;
@end
@implementation Control
- (NSWindow *)open {
  NSWindow *w = [[NSWindow alloc]
      initWithContentRect:NSMakeRect(120, 200, 460, 460)
                styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                          NSWindowStyleMaskResizable
                  backing:NSBackingStoreBuffered
                    defer:NO];
  w.releasedWhenClosed = NO;
  NSTextField *f = [NSTextField new];
  f.delegate = self;
  f.frame = NSMakeRect(22, 350, 416, 22);
  [w.contentView addSubview:f];
  [w makeKeyAndOrderFront:nil];
  return w;
}
- (void)step {
  if (self.windows.allObjects.count)
    abort();
  for (NSTextField *f in self.fields.allObjects)
    if (f.window || f.superview || f.stringValue.length || f.target ||
        f.action || f.currentEditor || f.nextKeyView || f.delegate)
      abort();
  if (self.cycle)
    printf("cycle=%ld fields=%lu\n", self.cycle, self.fields.allObjects.count);
  if (self.cycle == 15) {
    [self.anchor close];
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
    return;
  }
  ++self.cycle;
  NSWindow *w = [self open];
  NSTextField *f = (id)w.contentView.subviews.firstObject;
  [self.windows addObject:w];
  [self.fields addObject:f];
  [w makeFirstResponder:f];
  NSTextView *e = (id)f.currentEditor;
  if (!e)
    abort();
  e.string = @"京";
  e.selectedRange = NSMakeRange(0, 1);
  [NSNotificationCenter.defaultCenter
      postNotificationName:NSControlTextDidChangeNotification
                    object:f];
  f.delegate = nil;
  f.nextKeyView = nil;
  w.initialFirstResponder = nil;
  [w makeFirstResponder:nil];
  [w endEditingFor:nil];
  f.stringValue = @"";
  e.string = @"";
  [e.undoManager removeAllActions];
  [w.undoManager removeAllActions];
  [f removeFromSuperview];
  [w orderOut:nil];
  [w close];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 150 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
                   [self step];
                 });
}
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
  (void)notification;
  self.windows = [NSHashTable weakObjectsHashTable];
  self.fields = [NSHashTable weakObjectsHashTable];
  self.anchor = [self open];
  [NSApp activate];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 600 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
                   [self step];
                 });
}
@end
int main(void) {
  @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    __attribute__((objc_precise_lifetime)) Control *app = [Control new];
    NSApp.delegate = app;
    [NSApp run];
    NSApp.delegate = nil;
  }
  return 0;
}
