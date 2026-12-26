// Linked only to the unmodified generated module in the isolated test.
@import AppKit;
static void observe(id, const char *, NSInteger);
static void capture(id, id (*)(id, id), id);
#define NX_UI_REPLAY(s, m, a) capture(s, m, a)
#define NX_UI_TRACE(scope, kind, index) observe(scope, kind, index)
#define NX_UI_BACKGROUND 1
#import "naxus_desktop.m"

#include "check.h"
#include "geometry.h"
static NXScreen *screen;
static NSMutableArray *order, *nodes, *controls;
static NSInteger actions, evaluations, writes[4];
static NXMethod replay;
static id payload;
static int nested;
static void capture(id s, NXMethod method, id action) {
  if (!replay && s == screen) {
    replay = method;
    payload = [action copy];
  }
}
static void observe(id scope, const char *kind, NSInteger index) {
  NXScope *s = scope;
  if (screen && s != screen)
    return;
  if (!strcmp(kind, "action"))
    ++actions;
  if (!strcmp(kind, "evaluate"))
    ++evaluations;
  if (!strcmp(kind, "notify"))
    [order addObject:@[ @(index), @(s.pending.count > 0) ]];
  if (!strcmp(kind, "paragraph")) {
    // Only count the two fixed labels observed in city.test.js. The empty
    // result label belongs to the other branch and has its own lifetime.
    NXPart *p = [(NXScreen *)s parts][@(index)];
    if (p.attribute)
      ++writes[1];
    else if ([p.text hasPrefix:@"検索結果 "])
      ++writes[2];
  }
  if (!strcmp(kind, "notify") && nested) {
    int mode = nested;
    nested = 0;
    NXScreen *view = (id)s;
    if (mode == 1) {
      NSMutableString *value = [@"大阪" mutableCopy];
      for (NXPart *part in view.parts.allValues)
        if (part.kind == 4) {
          [view send:part.event part:part value:value];
          [value setString:@"別の値"];
        }
    } else {
      [view send:NXClose part:nil value:nil];
      CHECK(!view.closing);
    }
  }
  if (!strcmp(kind, "write"))
    ++writes[index];
}
static NSArray<NXPart *> *parts(NXScreen *s, int kind) {
  NSMutableArray *items = [NSMutableArray new];
  for (NXPart *p in s.parts.allValues)
    if (p.kind == kind)
      [items addObject:p];
  return [items sortedArrayUsingComparator:^NSComparisonResult(NXPart *a,
                                                               NXPart *b) {
    return [@(b.control.frame.origin.y) compare:@(a.control.frame.origin.y)];
  }];
}
#include "paint.h"
static NSControl *box(NXScreen *s) {
  return parts(s, 4).firstObject.control;
}
static id<NSTextInputClient> activeInput(NXScreen *s) {
  NSControl *f = box(s);
  return (id)(s.window.firstResponder == f ? (id)f : f.currentEditor);
}
static void edit(NXScreen *s, NSString *text) {
  NSControl *f = box(s);
  [s.window makeFirstResponder:f];
  if ([f isKindOfClass:NXLineInput.class]) {
    NXLineInput *input = (id)f;
    [input selectAll:nil];
    [input insertText:text replacementRange:NSMakeRange(NSNotFound, 0)];
    [input moveToBeginningOfLine:nil];
    if (text.length)
      [input moveRightAndModifySelection:nil];
    return;
  }
  NSTextView *e = (NSTextView *)f.currentEditor;
  CHECK(e);
  e.string = text;
  e.selectedRange = NSMakeRange(0, MIN(1, text.length));
  [NSNotificationCenter.defaultCenter
      postNotificationName:NSControlTextDidChangeNotification
                    object:f];
}
static NSArray *rows(void) {
  NSMutableArray *r = [NSMutableArray new];
  NSArray<NXPart *> *visible = parts(screen, 6);
  NXElement *input = parts(screen, 4).firstObject;
  CHECK(input.parent.kind == 3 && input.parent.parent.kind == 8);
  CHECK(input.parent.parent.parent == screen.root);
  CHECK(input.owner == input.parent.parent.owner);
  NXElement *branch = screen.root.children[4];
  CHECK(branch.kind == 9 && branch.children.count == 1);
  NXElement *content = branch.children.firstObject;
  if (!visible.count)
    CHECK(content.kind == 2 && !content.children.count);
  else {
    CHECK(content.kind == 10 && content.children.count == 1);
    NXElement *loop = content.children.firstObject;
    CHECK(loop.kind == 11 && [loop.children isEqual:visible]);
  }
  for (NXPart *p in visible) {
    CHECK(p.parent.parent == content && screen.elements[p.key] == p);
    CHECK([p.text isEqual:p.control.stringValue]);
    if (![nodes containsObject:p]) {
      [nodes addObject:p];
      [controls addObject:p.control];
    }
    CHECK([nodes indexOfObjectIdenticalTo:p] ==
          [controls indexOfObjectIdenticalTo:p.control]);
    [r addObject:[NSString
                     stringWithFormat:
                         @"%@%c", p.control.stringValue,
                         (int)('A' +
                               [nodes indexOfObjectIdenticalTo:p])]];
  }
  for (NXPart *prior in nodes)
    if (![visible containsObject:prior])
      CHECK(!prior.parent && !prior.control.superview && screen.elements[prior.key] != prior);
  return r;
}
static NSArray *snapshot(void) {
  NSArray *sel = screen.selectors;
  NSMutableArray *ids = [NSMutableArray new];
  for (NSArray *item in ui_get(screen, [sel[1] slot]))
    [ids addObject:item[0]];
  return @[ ui_get(screen, [sel[0] slot]), ids, ui_get(screen, [sel[2] slot]) ];
}
static void reset(void) {
  [order removeAllObjects];
  memset(writes, 0, sizeof writes);
  evaluations = 0;
}
static void record(NSString *phase) {
  pixels(screen);
  NSControl *f = box(screen);
  id<NSTextInputClient> e = activeInput(screen);
  NSArray<NXPart *> *labels = parts(screen, 2);
  CHECK(labels.count >= 2);
  if (![snapshot()[2] intValue] && [phase isEqual:@"flush"])
    CHECK(
        [labels[2].control.stringValue isEqual:@"該当する都市はありません。"]);
  NSDictionary *data = @{
    @"phase" : phase,
    @"value" : f.stringValue,
    @"query" : labels[0].attribute,
    @"label" : labels[0].control.stringValue,
    @"count" : labels[1].control.stringValue,
    @"rows" : rows(),
    @"active" : @(screen.subscriptions.count),
    @"pending" : @(screen.pending.count),
    @"actions" : @(actions),
    @"snapshot" : snapshot(),
    @"order" : order,
    @"selection" : @[
      @(e != nil), @(e.selectedRange.location), @(NSMaxRange(e.selectedRange))
    ],
    @"writes" : @[ @(writes[0]), @(writes[1]), @(writes[2]), @(writes[3]) ]
  };
  NSData *json = [NSJSONSerialization dataWithJSONObject:data
                                                 options:0
                                                   error:nil];
  printf("sample %s\n", [[NSString alloc] initWithData:json
                                              encoding:NSUTF8StringEncoding]
                            .UTF8String);
}
static void extra(void);
static void repeat(NXScreen *, int);
static NSHashTable *liveWindows, *liveFields, *liveScopes;
static NSHashTable *liveElements;
static void step(NSUInteger index) {
  NSArray *inputs = @[ @"京", @"大阪", @"札幌", @"" ];
  if (index < inputs.count) {
    reset();
    if (index == 3)
      [parts(screen, 5).lastObject.control performClick:nil];
    else
      edit(screen, inputs[index]);
    record(@"sync");
    dispatch_async(dispatch_get_main_queue(), ^{
      record(@"flush");
      step(index + 1);
    });
    return;
  }
  puts("baseline done");
  extra();
}
@interface NXLaunch : NSObject
@end
@implementation NXLaunch
+ (void)load {
  @autoreleasepool {
    order = [NSMutableArray new];
    nodes = [NSMutableArray new];
    controls = [NSMutableArray new];
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *n) {
                  (void)n;
                  if (getenv("NX_CITY_REPEAT")) {
                    liveWindows = [NSHashTable weakObjectsHashTable];
                    liveFields = [NSHashTable weakObjectsHashTable];
                    liveScopes = [NSHashTable weakObjectsHashTable];
                    dispatch_after(
                        dispatch_time(DISPATCH_TIME_NOW, 600 * NSEC_PER_MSEC),
                        dispatch_get_main_queue(), ^{
                          NXApplication *app = (id)NSApp.delegate;
                          repeat(app.screens.firstObject, 15);
                        });
                    return;
                  }
                  dispatch_after(
                      dispatch_time(DISPATCH_TIME_NOW, 200 * NSEC_PER_MSEC),
                      dispatch_get_main_queue(), ^{
                        NXApplication *app = (id)NSApp.delegate;
                        screen = app.screens.firstObject;
                        CHECK(screen.window.visible);
                        if (expectedStage()) {
                          CALayer *layer = screen.canvas.graphics.layer;
                          CHECK(layer.presentationLayer.contents == layer.contents && layer.contents);
                        }
                        record(@"initial");
                        step(0);
                      });
                }];
  }
}
@end

static NSHashTable *resources;
static void watch(NXScreen *s) {
  if (!resources)
    resources = [NSHashTable weakObjectsHashTable];
  if (expectedStage()) {
    CHECK(s.canvas.graphics.retainedBands);
    [resources addObject:s.canvas];
    [resources addObject:s.canvas.graphics];
    [resources addObject:s.canvas.graphics.retainedBands];
  }
  if (!liveElements)
    liveElements = [NSHashTable weakObjectsHashTable];
  for (NXPart *p in s.parts.allValues) {
    if (p.buttonState) {
      [resources addObject:p.control];
      [resources addObject:p.buttonState];
      [resources addObject:buttonMetrics(p)];
    }
  }
  for (NXElement *node in s.elements.allValues)
    [liveElements addObject:node];
  [liveScopes addObject:s];
  if (expectedStage() == 4) {
    CHECK([box(s) isKindOfClass:NXLineInput.class]);
    NXTextLine *line = ((NXLineInput *)box(s)).row;
    CHECK(line.graphics.retainedBands && line.image.contents);
    [resources addObject:line];
    [resources addObject:line.buffer];
    [resources addObject:line.graphics];
    [resources addObject:line.graphics.retainedBands];
  }
  [liveFields addObject:box(s)];
  [liveWindows addObject:s.window];
}
static void verifyDetached(void) {
  fprintf(stderr, "weak windows=%lu owners=%lu fields=%lu\n",
          liveWindows.allObjects.count, liveScopes.allObjects.count,
          liveFields.allObjects.count);
  CHECK(!liveWindows.allObjects.count && !liveScopes.allObjects.count);
  CHECK(!liveElements.allObjects.count && !resources.allObjects.count);
  for (NSTextField *f in liveFields.allObjects) {
    CHECK(!f.stringValue.length && !f.window && !f.superview && (![f isKindOfClass:NSTextField.class] || !f.delegate) &&
          !f.target && !f.action && !f.currentEditor && !f.nextKeyView);
  }
}
// Store-only failure contracts. None of these callbacks implements app logic.
static int calls;
static id put(id scope, id arg) {
  ui_set(scope, 1, arg);
  return nil;
}
static id failReduce(id scope, id arg) {
  put(scope, arg);
  [NSException raise:@"test" format:@"action"];
  return nil;
}
static id project(id scope, id arg) {
  (void)arg;
  id value = ui_get(scope, 1);
  if ([value isEqual:@2])
    [NSException raise:@"test" format:@"selector"];
  return value;
}
static id receive(id scope, id arg) {
  ++calls;
  if ([arg isEqual:@3])
    [NSException raise:@"test" format:@"receiver"];
  @try {
    ui_action(scope, put, @9);
    CHECK(0);
  } @catch (NSException *e) {
    CHECK([e.reason containsString:@"reentrant"]);
  }
  return nil;
}
static void contracts(void) {
  NXScope *s = [NXScope new];
  ui_attach(s, 0);
  ui_set(s, 1, @0);
  ui_project(s, 2, project);
  ui_dep(s, 1);
  ui_subscribe(s, 0, 2, receive);
  for (int i = 1; i <= 3; i++) {
    @try {
      ui_action(s, i == 1 ? failReduce : put, @(i));
      CHECK(0);
    } @catch (NSException *e) {
      CHECK([e.name isEqual:@"test"] && !s.busy);
      CHECK([ui_get(s, 1) intValue] == (i == 3 ? 3 : 0));
      CHECK([ui_get(s, 2) isEqual:ui_get(s, 1)]);
    }
  }
  ui_action(s, put, @4);
  CHECK(calls == 3 && [ui_get(s, 2) isEqual:@4]);
  ui_detach(s, 0);
  CHECK(!s.subscriptions.count && !s.pending.count);
  puts("store rollback and reentry ok");
}
static void repeat(NXScreen *anchor, int cycles) {
  verifyDetached();
  if (cycles < 15)
    printf("cycle=%d fields=%lu\n", 15 - cycles, liveFields.allObjects.count);
  if (!cycles) {
    if (getenv("NX_CITY_TRACE") && liveFields.allObjects.count) {
      fprintf(stderr, "trace %p\n", liveFields.allObjects.firstObject);
      fflush(stderr);
      [NSThread sleepForTimeInterval:10];
    }
    puts("15 repeated closures ok");
    [anchor send:NXQuit part:nil value:nil];
    return;
  }
  NXApplication *app = (id)NSApp.delegate;
  NXScreen *s = [app open];
  watch(s);
  edit(s, @"京");
  CHECK(s.pending.count == 2 && s.scheduled);
  [s send:NXClose part:nil value:nil];
  CHECK(!s.owners.count && !s.pending.count && !s.scheduled &&
        !s.subscriptions.count);
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 150 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
                   repeat(anchor, cycles - 1);
                 });
}

#include "events.h"

static void extra(void) {
  contracts();
  liveWindows = [NSHashTable weakObjectsHashTable];
  liveFields = [NSHashTable weakObjectsHashTable];
  liveScopes = [NSHashTable weakObjectsHashTable];
  watch(screen);
  NXApplication *app = (id)NSApp.delegate;
  NXScreen *other = [app open];
  CHECK(other.owners != screen.owners && other.values != screen.values);
  [screen.window makeKeyAndOrderFront:nil];
  edit(screen, @"京");
  [screen flush];
  if (expectedStage() >= 3) {
    buttonEvents(screen);
    edit(screen, @"京");
    [screen flush];
  }
  puts("report begin");
  [parts(screen, 5).firstObject.control performClick:nil];
  puts("report end");
  [screen flush];
  NSInteger before = actions;
  reset();
  // Inject a duplicate notification even if the editor suppresses no-op edits.
  [screen changed:box(screen)];
  [screen flush];
  CHECK(actions == before + 1 && !evaluations && !order.count);
  CHECK(!(writes[0] || writes[1] || writes[2] || writes[3]));
  edit(screen, @"東京");
  [screen flush];
  reset();
  edit(screen, @"大阪");
  [screen flush];
  CHECK(order.count == 2 && !writes[2]);
  edit(screen, @"札幌");
  [screen flush];
  NSControl *empty = parts(screen, 2).lastObject.control;
  reset();
  edit(screen, @"名古屋");
  [screen flush];
  CHECK(empty == parts(screen, 2).lastObject.control && order.count == 1);
  edit(screen, @"京");
  [screen flush];
  NXPart *first = parts(screen, 6).firstObject;
  NXPart *second = parts(screen, 6).lastObject;
  NSControl *row = first.control;
  reset();
  edit(screen, @"札幌");
  edit(screen, @"京");
  CHECK(order.count == 8);
  [screen flush];
  CHECK(row == parts(screen, 6).firstObject.control);
  CHECK([box(other).stringValue isEqual:@""] && parts(other, 6).count == 3);
  // The unstyled path and the CSS panels use the same geometry.
  NSControl *field = box(screen);
  id<NSTextInputClient> editor = activeInput(screen);
  NSRange selection = editor.selectedRange;
  NSArray *bindings = [screen.subscriptions copy];
  CHECK(editor && bindings.count == 4);
  geometry(screen);
  pixels(screen);
  [screen.window setContentSize:NSMakeSize(340, 460)];
  geometry(screen);
  pixels(screen);
  CHECK(first.layout.frame.width == 340 - 42 - 22);
  double top = first.layout.frame.y;
  // Reject duplicates before mutating the already visible rows.
  int list = [screen.selectors[1] slot];
  NSArray *old = ui_get(screen, list);
  NSNumber *key = nil;
  for (NSNumber *slot in screen.values)
    if ([screen.values[slot] isEqual:old] && slot.intValue != list)
      key = slot;
  CHECK(key);
  ui_set(screen, key.intValue, @[ old[0], old[0] ]);
  [screen send:NXRender part:nil value:nil];
  CHECK(row == parts(screen, 6).firstObject.control &&
        parts(screen, 6).count == 2);
  CHECK(first.parent.children.firstObject == first && !screen.draft);
  CHECK(first.layout.frame.y == top);
  geometry(screen);
  pixels(screen);
  ui_set(screen, key.intValue, @[ old[1], old[0] ]);
  [screen send:NXRender part:nil value:nil];
  CHECK(first.parent.children.firstObject == second &&
        first.parent.children.lastObject == first);
  CHECK(parts(screen, 6).firstObject == second && first.control == row);
  CHECK(second.layout.frame.y == top && first.layout.frame.y > top);
  geometry(screen);
  pixels(screen);
  [screen.window setContentSize:NSMakeSize(460, 460)];
  geometry(screen);
  pixels(screen);
  CHECK(box(screen) == field && activeInput(screen) == editor &&
        NSEqualRanges(editor.selectedRange, selection) &&
        [bindings isEqual:screen.subscriptions]);
  ui_set(screen, key.intValue, old);
  [screen send:NXRender part:nil value:nil];
  CHECK(row == parts(screen, 6).firstObject.control);
  longList(screen, key.intValue, old);
  NXPart *stale = parts(screen, 4).firstObject;
  [screen send:NXDetach part:nil value:nil];
  CHECK(!stale.parent && !screen.elements[stale.key]);
  CHECK(screen.subscriptions.count == 3 && !screen.outputs.count);
  [screen send:NXAttach part:nil value:nil];
  [screen send:NXRender part:nil value:nil];
  CHECK(screen.subscriptions.count == 4 && screen.outputs.count == 1);
  before = actions;
  [screen send:stale.event part:stale value:@"古い通知"];
  CHECK(actions == before && !stale.control.stringValue.length &&
        !stale.control.target);
  nested = 1;
  edit(screen, @"東京");
  [screen flush];
  CHECK(actions == before + 2 && [snapshot()[0] isEqual:@"大阪"]);
  if (expectedStage() >= 3) {
    // Simulate a lost device on the independent window.
    NXActionView *replaced = (id)parts(other, 5).lastObject.control;
    NXMacGraphics *g = other.canvas.graphics;
    [g stop];
    [other repaint];
    CHECK(!other.canvas && !g.layer.superlayer && !g.layer.contents);
    for (NXPart *p in other.parts.allValues)
      CHECK(!p.customPaint && !p.control.layer.mask);
    CHECK(!replaced.window && ![replaced accessibilityPerformPress]);
    CHECK(![other.focusOrder containsObject:replaced]);
    CHECK([parts(other, 5).lastObject.control isKindOfClass:NSButton.class]);
    edit(other, @"京");
    [other flush];
    [parts(other, 5).lastObject.control performClick:nil];
    [other flush];
    CHECK(!box(other).stringValue.length && parts(other, 6).count == 3);
  }
  NSControl *clear = parts(screen, 5).lastObject.control;
  NSRect frame = clear.accessibilityFrame;
  id ax = [screen.window accessibilityHitTest:NSMakePoint(NSMidX(frame), NSMidY(frame))];
  CHECK(ax && (ax == clear || ax == clear.cell));
  before = actions;
  BOOL performed = [ax accessibilityPerformPress];
  [screen flush];
  fprintf(stderr, "AX %s pressed %d delta %ld\n", NSStringFromClass([ax class]).UTF8String, performed, actions-before);
  CHECK(actions == before + 1 && !box(screen).stringValue.length);
  puts("extra ok");
  watch(screen);
  nested = 2;
  edit(screen, @"札幌");
  CHECK(screen.closing && !screen.pending.count && !screen.scheduled);
  CHECK(!screen.owners.count && !screen.subscriptions.count &&
        !screen.outputs.count);
  reset();
  ui_action(screen, replay, payload);
  CHECK([snapshot()[0] isEqual:@"京"] && !order.count && !screen.pending.count);
  CHECK(!screen.parts.count && !screen.queue.count);
  if (expectedStage() >= 3) {
    before = actions;
    CHECK(![clear accessibilityPerformPress]);
    [clear performClick:nil];
    CHECK(actions == before);
  }
  CHECK(!screen.elements.count && !screen.root.children.count);
  puts("disposed active=0 pending=0 stale=0");
  screen = nil;
  CHECK(!stale.parent);
  [nodes removeAllObjects];
  [controls removeAllObjects];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 200 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
                   verifyDetached();
                   printf("released windows=%lu owners=%lu fields=%lu\n",
                          liveWindows.allObjects.count,
                          liveScopes.allObjects.count,
                          liveFields.allObjects.count);
                   [other send:NXQuit part:nil value:nil];
                 });
}
