// Observe the generated entry and normal AppKit controls without taking focus.
@import AppKit;
#include "../desktop-city/check.h"
static void observe(id, const char *, NSInteger);
static void capture(id (*)(id, id), id);
#define NX_UI_TRACE(s, kind, index) observe(s, kind, index)
#define NX_UI_REPLAY(s, method, action) capture(method, action)
#define NX_UI_BACKGROUND 1
#import "naxus_desktop.m"

static NSMutableArray *order;
static int actions;
static NXMethod replay;
static id payload;
static void capture(NXMethod method, id action) {
  if (!replay) {
    replay = method;
    payload = [action copy];
  }
}
static void observe(id scope, const char *kind, NSInteger index) {
  // Count UI actions separately from the direct Store replay after close.
  if (!strcmp(kind, "action") && ![(NXScreen *)scope closing])
    ++actions;
  if (!strcmp(kind, "notify"))
    [order addObject:@(index)];
}
static NXPart *find(NXScreen *s, int kind, NSString *text) {
  for (NXPart *p in s.parts.allValues)
    if (p.kind == kind && (!text || [p.text isEqual:text]))
      return p;
  return nil;
}
static void record(NXScreen *s, NSString *phase) {
  NSMutableArray *ids = [NSMutableArray new], *labels = [NSMutableArray new];
  NSMutableArray *rows = [NSMutableArray new];
  for (NSArray *row in ui_get(s, s.selectors[1].slot))
    [ids addObject:row[0]];
  for (id key in s.layoutKeys) {
    NXPart *p = s.parts[key];
    if (p.kind == 2)
      [labels addObject:p.control.stringValue];
    if (p.kind == 6)
      [rows addObject:p.control.stringValue];
  }
  NSDictionary *sample = @{
    @"phase": phase, @"actions": @(actions), @"order": order,
    @"active": @(s.subscriptions.count), @"outputs": @(s.outputs.count),
    @"pending": @(s.pending.count),
    @"snapshot": @[ ui_get(s, s.selectors[0].slot), ids, ui_get(s, s.selectors[2].slot) ],
    @"value": find(s, 4, nil).control.stringValue ?: NSNull.null,
    @"labels": labels, @"rows": rows
  };
  NSData *data = [NSJSONSerialization dataWithJSONObject:sample options:0 error:nil];
  CHECK(data);
  printf("sample %.*s\n", (int)data.length, (const char *)data.bytes);
  [order removeAllObjects];
}
static void edit(NXScreen *s, NSString *word) {
  NSControl *f = find(s, 4, nil).control;
  if ([f isKindOfClass:NXLineInput.class]) {
    NXLineInput *input = (id)f;
    if ([input.stringValue isEqual:word])
      [s changed:input]; // Match the explicit duplicate input in the Web trace.
    else {
      [input selectAll:nil];
      [input insertText:word replacementRange:NSMakeRange(NSNotFound, 0)];
    }
    return;
  }
  CHECK(f);
  f.stringValue = word;
  [NSNotificationCenter.defaultCenter postNotificationName:NSControlTextDidChangeNotification object:f];
}
static void click(NXScreen *s, NSString *text) {
  NSControl *button = find(s, 5, text).control;
  CHECK(button && (button.action || [button isKindOfClass:NXActionView.class]));
  [button performClick:nil];
  [s flush];
}
static void exercise(NXScreen *s) {
#ifdef NX_UI_OFFSCREEN
  CHECK(s.window && !s.window.visible && !NSApp.active);
#else
  CHECK(s.window.visible);
#endif
  if (getenv("NX_DUPLICATE")) {
    NSMutableArray<NXPart *> *fields = [NSMutableArray new];
    for (id key in s.layoutKeys)
      if ([(NXPart *)s.parts[key] kind] == 4)
        [fields addObject:s.parts[key]];
    CHECK(fields.count == 2 && s.owners.count == 4);
    NXPart *left = fields[0], *right = fields[1];
    CHECK(left.owner != right.owner && left.control != right.control);
    CHECK(left.event == right.event && s.outputs.count == 3);
    NSUInteger active = s.subscriptions.count;
    [s send:left.event part:left value:@"大阪"];
    [s flush];
    CHECK([right.control.stringValue isEqual:@"大阪"]);
    [s send:NXDetach part:nil value:@(left.owner)];
    [s send:NXRender part:nil value:nil];
    CHECK(s.outputs.count == 2 && s.subscriptions.count == active - 1);
    CHECK(![s.pending containsObject:@(left.owner)] && !left.control.target);
    CHECK(right.control == find(s, 4, nil).control);
    [s send:right.event part:right value:@"京"];
    [s flush];
    [s send:NXAttach part:nil value:@(left.owner)];
    [s send:NXRender part:nil value:nil];
    CHECK(s.outputs.count == 3 && s.subscriptions.count == active);
    CHECK(![s.owners[@(left.owner)] isEqual:left.generation]);
    [s send:left.event part:left value:@"stale"];
    [s flush];
    CHECK([right.control.stringValue isEqual:@"京"]);
    [s send:NXClose part:nil value:nil];
    CHECK(s.closing && !s.owners.count && !s.subscriptions.count);
    puts("duplicate pass");
    return;
  }
  CHECK(s.owners.count == 3 && s.selectors.count == 3);
  record(s, @"mount");
  for (NSString *word in @[ @"京", @"東京", @"京都", @"京都", @"札幌" ]) {
    edit(s, word);
    record(s, @"sync");
    [s flush];
    record(s, @"flush");
  }
  click(s, @"大阪で検索");
  record(s, @"summary output");
  NXPart *summary = find(s, 5, @"大阪で検索");
  NXPart *input = find(s, 4, nil);
  CHECK(summary && input && summary.owner != input.owner);
  NSNumber *slot = nil;
  for (NSNumber *key in s.outputs)
    if ([(NXBinding *)s.outputs[key] owner] == summary.owner)
      slot = key;
  CHECK(slot);
  edit(s, @"京");
  [s send:NXDetach part:nil value:@(summary.owner)];
  CHECK(!s.outputs[slot] && !summary.control.target);
  [s send:summary.event part:summary value:nil];
  ui_emit(s, slot.intValue, @"stale");
  [s flush];
  record(s, @"drop summary");
  click(s, @"検索条件をクリア");
  click(s, @"京で検索");
  record(s, @"input alone");
  [s send:NXAttach part:nil value:@(summary.owner)];
  [s send:NXAttach part:nil value:@(summary.owner)];
  [s send:NXRender part:nil value:nil];
  [s send:summary.event part:summary value:nil];
  CHECK(input.control == find(s, 4, nil).control);
  record(s, @"restore summary");
  NSControl *survivor = find(s, 5, @"大阪で検索").control;
  [s send:NXDetach part:nil value:@(input.owner)];
  [s send:NXDetach part:nil value:@(input.owner)];
  [s send:input.event part:input value:@"stale"];
  click(s, @"大阪で検索");
  CHECK(survivor == find(s, 5, @"大阪で検索").control);
  record(s, @"summary alone");
  [s send:NXAttach part:nil value:@(input.owner)];
  [s send:NXRender part:nil value:nil];
  [s send:input.event part:input value:@"stale"];
  record(s, @"restore input");
  click(s, @"検索条件をクリア");
  record(s, @"clear");
  edit(s, @"京");
  CHECK(s.pending.count && replay);
  [s.window performClose:nil];
  CHECK(s.closing && !s.window && !s.parts.count && !s.owners.count);
  CHECK(!s.scheduled && !s.queue.count && !s.outputs.count && !s.subscriptions.count);
  ui_action(s, replay, payload);
  record(s, @"closed");
}
@interface StateProbe : NSObject
@end
@implementation StateProbe
+ (void)load {
  @autoreleasepool {
    order = [NSMutableArray new];
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil queue:nil usingBlock:^(NSNotification *note) {
          (void)note;
          dispatch_async(dispatch_get_main_queue(), ^{
            NXApplication *app = (id)NSApp.delegate;
            exercise(app.screens.firstObject);
          });
        }];
  }
}
@end
