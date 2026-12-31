// Observation only. Resolve the parts created by the ordinary SDK application
// each time, since a move disconnects the old AppKit input client.
#import <AppKit/AppKit.h>
#include "../desktop-city/check.h"

@protocol SDKScreen
- (void)flush;
- (void)togglePane:(id)sender;
@end

static id screen(void) {
  CHECK([NSApp.delegate isKindOfClass:NSClassFromString(@"NXApplication")]);
  NSArray *screens = [(id)NSApp.delegate valueForKey:@"screens"];
  CHECK(screens.count == 1);
  NSWindow *window = [screens.firstObject valueForKey:@"window"];
  CHECK(window && window.delegate == screens.firstObject && [NSApp.windows containsObject:window]);
  return screens.firstObject;
}

static id part(id view, int kind, NSString *label) {
  NSDictionary *parts = [view valueForKey:@"parts"];
  for (id key in [view valueForKey:@"layoutKeys"]) {
    id item = parts[key];
    if ([[item valueForKey:@"kind"] intValue] != kind)
      continue;
    if (kind == 4 && ![[item valueForKey:@"control"] isKindOfClass:NSClassFromString(@"NXTextArea")])
      continue;
    if (!label || [[item valueForKey:@"text"] isEqual:label])
      return item;
  }
  return nil;
}

static void flushScreen(id view) {
  [(id<SDKScreen>)view flush];
  CHECK(![[view valueForKey:@"failed"] boolValue]);
}

static void click(id view, NSString *label) {
  NSControl *button = [part(view, 5, label) valueForKey:@"control"];
  CHECK(button && button.window == [view valueForKey:@"window"]);
  if ([button isKindOfClass:NSClassFromString(@"NXActionView")])
    CHECK([button accessibilityPerformPress]);
  else
    CHECK(button.target == view && [button sendAction:button.action to:button.target]);
  flushScreen(view);
}

static void statusIs(id view, NSString *expected) {
  CHECK([[part(view, 2, nil) valueForKey:@"text"] isEqual:expected]);
}

static NSControl *moveEditor(id item, NSWindow *main) {
  NSControl *old = [item valueForKey:@"control"];
  id buffer = [old valueForKeyPath:@"row.buffer"];
  NSNumber *generation = [item valueForKey:@"connection"];
  NSWindow *from = [item valueForKey:@"auxiliary"];
  CHECK(buffer && [old.window makeFirstResponder:old]);
  CHECK([NSApp sendAction:@selector(togglePane:) to:old from:old]);
  NSControl *next = [item valueForKey:@"control"];
  NSWindow *to = [item valueForKey:@"auxiliary"];
  CHECK((from == nil) != (to == nil));
  CHECK(![old valueForKey:@"row"] && !old.target && next != old);
  CHECK(![generation isEqual:[item valueForKey:@"connection"]]);
  CHECK(next.window == (to ?: main) && next.window.firstResponder == next);
  CHECK([next valueForKeyPath:@"row.buffer"] == buffer);
  return next;
}
