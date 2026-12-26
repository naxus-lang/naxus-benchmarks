// Deliver to the test window. No global event injection or settings changes.
static void mouse(NSWindow *w, NSEventType type, NSPoint at) {
  [w sendEvent:[NSEvent mouseEventWithType:type location:at modifierFlags:0
      timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber
      context:nil eventNumber:1 clickCount:1 pressure:1]];
}

static NSEvent *keyEvent(NSWindow *w, NSString *text, BOOL down, BOOL repeat) {
  return [NSEvent keyEventWithType:down ? NSEventTypeKeyDown : NSEventTypeKeyUp
      location:NSZeroPoint modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime
      windowNumber:w.windowNumber context:nil characters:text charactersIgnoringModifiers:text
      isARepeat:repeat keyCode:[text isEqual:@" "] ? 49 : [text isEqual:@"\t"] ? 48 : 36];
}

static void buttonEvents(NXScreen *s) {
  NSWindow *w = s.window;
  // Background probes need a key window for NSWindow to deliver mouseDown.
  [w becomeKeyWindow];
  NXPart *p = parts(s, 5).lastObject;
  NXActionView *view = (id)p.control;
  NXButtonState *state = p.buttonState;
  CHECK([view isKindOfClass:NXActionView.class] && !view.target && !view.action);
  CHECK(!view.sizing.window && !view.sizing.target && !view.sizing.action);
  CHECK([view.accessibilityRole isEqual:NSAccessibilityButtonRole] &&
        [view.accessibilityLabel isEqual:p.text]);
  NSPoint here = NSMakePoint(NSMidX(view.frame), NSMidY(view.frame));
  NSPoint away = NSMakePoint(1, 1);
  NSInteger before = actions;
  NXMacGraphics *g = s.canvas.graphics;
  NSUInteger sent = g.submitted;
  [view mouseEntered:[NSEvent enterExitEventWithType:NSEventTypeMouseEntered
      location:here modifierFlags:0 timestamp:0 windowNumber:w.windowNumber
      context:nil eventNumber:0 trackingNumber:0 userData:NULL]];
  CHECK(state.hovered && !state.pressed && g.submitted > sent && g.updated && g.reused);
  pixels(s);
  mouse(w, NSEventTypeLeftMouseDown, here);
  CHECK(state.pressed && state.focused && w.firstResponder == view);
  pixels(s);
  mouse(w, NSEventTypeLeftMouseDragged, away);
  CHECK(!state.hovered && !state.pressed && state.captured);
  mouse(w, NSEventTypeLeftMouseUp, away);
  CHECK(!state.captured && actions == before);
  mouse(w, NSEventTypeLeftMouseDown, here);
  [w sendEvent:keyEvent(w, @"\x1b", YES, NO)];
  mouse(w, NSEventTypeLeftMouseUp, here);
  CHECK(actions == before && !state.pressed);
  mouse(w, NSEventTypeLeftMouseDown, here);
  [s windowDidResignKey:[NSNotification notificationWithName:NSWindowDidResignKeyNotification object:w]];
  mouse(w, NSEventTypeLeftMouseUp, here);
  CHECK(!state.pressed && actions == before);
  mouse(w, NSEventTypeLeftMouseDown, here);
  mouse(w, NSEventTypeLeftMouseDragged, away);
  mouse(w, NSEventTypeLeftMouseDragged, here);
  CHECK(state.pressed && state.hovered);
  mouse(w, NSEventTypeLeftMouseUp, here);
  [view mouseUp:[NSEvent mouseEventWithType:NSEventTypeLeftMouseUp location:here
      modifierFlags:0 timestamp:0 windowNumber:w.windowNumber context:nil
      eventNumber:1 clickCount:1 pressure:0]];
  [s flush];
  CHECK(actions == before + 1 && !state.pressed && !box(s).stringValue.length);
  for (NSString *text in @[@" ", @"\r"]) {
    before = actions;
    [w sendEvent:keyEvent(w, text, YES, NO)];
    [w sendEvent:keyEvent(w, text, YES, YES)];
    CHECK(state.pressed && actions == before);
    [w sendEvent:keyEvent(w, text, NO, NO)];
    [w sendEvent:keyEvent(w, text, NO, NO)];
    [s flush];
    CHECK(!state.pressed && actions == before + 1);
  }
  before = actions;
  [w sendEvent:keyEvent(w, @" ", YES, NO)];
  [w sendEvent:keyEvent(w, @"\t", YES, NO)];
  CHECK(!state.focused && !state.pressed && box(s).currentEditor == w.firstResponder);
  NXActionView *first = (id)parts(s, 5).firstObject.control;
  CHECK([w makeFirstResponder:first] && first.part.buttonState.focused);
  [w sendEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint
      modifierFlags:NSEventModifierFlagShift timestamp:0 windowNumber:w.windowNumber
      context:nil characters:@"\x19" charactersIgnoringModifiers:@"\t" isARepeat:NO keyCode:48]];
  CHECK(!first.part.buttonState.focused && box(s).currentEditor == w.firstResponder);
  NXFieldEditor *editor = (id)box(s).currentEditor;
  [editor setMarkedText:@"きょう" selectedRange:NSMakeRange(3, 0)
       replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(editor.hasMarkedText);
  for (NSString *text in @[@" ", @"\r"]) {
    CHECK(![view handleKey:keyEvent(w, text, YES, NO) down:YES]);
    CHECK(![view handleKey:keyEvent(w, text, NO, NO) down:NO]);
  }
  CHECK(editor.hasMarkedText && !state.pressed && actions == before);
  [editor setMarkedText:@"" selectedRange:NSMakeRange(0, 0)
       replacementRange:NSMakeRange(NSNotFound, 0)];
  [s flush];
  CHECK(actions == before);
  puts("PASS button events");
}
