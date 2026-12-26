// No global event posting or input source changes. IME mode is opt-in.
#import <Carbon/Carbon.h>
static void serve(NXScreen *s);
static const int64_t marker = 0x4e584b59;
static BOOL interrupted;
static BOOL awaitingKey;
static void startWhenIdle(NXScreen *s, int attempts) {
  if (CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState,
                                             kCGAnyInputEventType) < 2.0) {
    if (!attempts) {
      reply(error(@"desktop-busy"));
      [s.window performClose:nil];
      return;
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC),
                   dispatch_get_main_queue(), ^{
                     startWhenIdle(s, attempts - 1);
                   });
    return;
  }
  [s.window makeKeyAndOrderFront:nil];
  [NSApp activate];
  serve(s);
}
static void startIME(NXScreen *s) {
  s.window.title = @"Naxus Desktop Test — IME";
  [NSEvent
      addLocalMonitorForEventsMatchingMask:NSEventMaskKeyDown |
                                           NSEventMaskKeyUp |
                                           NSEventMaskLeftMouseDown
                                   handler:^NSEvent *(NSEvent *event) {
                                     if (!event.CGEvent ||
                                         CGEventGetIntegerValueField(
                                             event.CGEvent,
                                             kCGEventSourceUserData) !=
                                             marker) {
                                       if (event.type != NSEventTypeKeyUp)
                                         interrupted = YES;
                                       return nil;
                                     }
                                     if (event.type == NSEventTypeKeyUp &&
                                         awaitingKey) {
                                       awaitingKey = NO;
                                       dispatch_async(
                                           dispatch_get_main_queue(), ^{
                                             reply(
                                                 interrupted
                                                     ? error(@"external-input")
                                                     : @{
                                                         @"actions" :
                                                             @(actionCount)
                                                       });
                                           });
                                     }
                                     return event;
                                   }];
  startWhenIdle(s, 24);
}
static BOOL japanese(NSControl *c) {
  NSTextInputContext *ctx = editor(c).inputContext;
  return NSApp.active && c.window.keyWindow &&
         ctx == NSTextInputContext.currentInputContext &&
         [ctx.selectedKeyboardInputSource
             isEqual:@"com.apple.inputmethod.Kotoeri.RomajiTyping.Japanese"];
}
static NSDictionary *press(NSControl *c, NSString *key) {
  NSDictionary *special = @{
    @"ArrowLeft" : @[ @(kVK_LeftArrow), @"\uF702" ],
    @"ArrowRight" : @[ @(kVK_RightArrow), @"\uF703" ],
    @"ArrowUp" : @[ @(kVK_UpArrow), @"\uF700" ],
    @"ArrowDown" : @[ @(kVK_DownArrow), @"\uF701" ],
    @"Tab" : @[ @(kVK_Tab), @"\t" ],
    @"Enter" : @[ @(kVK_Return), @"\r" ],
    @"Escape" : @[ @(kVK_Escape), @"\x1b" ],
    @"Space" : @[ @(kVK_Space), @" " ],
    @"Backspace" : @[ @(kVK_Delete), @"\x7f" ],
    @"Delete" : @[ @(kVK_ForwardDelete), @"\uF728" ]
  };
  BOOL shift = [key hasPrefix:@"Shift+"];
  if (shift)
    key = [key substringFromIndex:6];
  NSEventModifierFlags flags = shift ? NSEventModifierFlagShift : 0;
  if ([key hasPrefix:@"Arrow"])
    flags |= NSEventModifierFlagFunction | NSEventModifierFlagNumericPad;
  NSArray *pair = special[key];
  NSString *text = pair.lastObject;
  CGKeyCode code = [pair.firstObject unsignedShortValue];
  if (!pair) {
    // Apple Romaji input uses the US positions for these letters.
    static const CGKeyCode letters[] = {
        kVK_ANSI_A, kVK_ANSI_B, kVK_ANSI_C, kVK_ANSI_D, kVK_ANSI_E, kVK_ANSI_F,
        kVK_ANSI_G, kVK_ANSI_H, kVK_ANSI_I, kVK_ANSI_J, kVK_ANSI_K, kVK_ANSI_L,
        kVK_ANSI_M, kVK_ANSI_N, kVK_ANSI_O, kVK_ANSI_P, kVK_ANSI_Q, kVK_ANSI_R,
        kVK_ANSI_S, kVK_ANSI_T, kVK_ANSI_U, kVK_ANSI_V, kVK_ANSI_W, kVK_ANSI_X,
        kVK_ANSI_Y, kVK_ANSI_Z};
    unichar letter = key.length == 1 ? [key characterAtIndex:0] : 0;
    if (letter < 'a' || letter > 'z')
      return error(@"unsupported-key");
    code = letters[letter - 'a'];
    text = shift ? key.uppercaseString : key;
  }
  if (useIME && !japanese(c))
    return error(@"ime-unavailable");
  if (shift && code == kVK_Tab)
    text = @"\x19";
  for (NSNumber *kind in @[ @(NSEventTypeKeyDown), @(NSEventTypeKeyUp) ]) {
    NSEventType type = kind.unsignedIntegerValue;
    if (useIME) {
      CGEventRef raw =
          CGEventCreateKeyboardEvent(NULL, code, type == NSEventTypeKeyDown);
      if (!raw)
        return error(@"no-key-event");
      CGEventSetFlags(raw, (CGEventFlags)flags);
      CGEventSetIntegerValueField(raw, kCGEventSourceUserData, marker);
      NSEvent *event = [NSEvent eventWithCGEvent:raw];
      CFRelease(raw);
      if (!event)
        return error(@"no-key-event");
      if (type == NSEventTypeKeyUp)
        awaitingKey = YES;
      [NSApp postEvent:event atStart:NO]; // This process only.
    } else {
      [c.window
          sendEvent:[NSEvent keyEventWithType:type
                                           location:NSZeroPoint
                                      modifierFlags:flags
                                          timestamp:NSProcessInfo.processInfo
                                                        .systemUptime
                                       windowNumber:c.window.windowNumber
                                            context:nil
                                         characters:text
                        charactersIgnoringModifiers:text
                                          isARepeat:NO
                                            keyCode:code]];
    }
  }
  return @{};
}
