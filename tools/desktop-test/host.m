// Compiled only into a test executable, with the unmodified desktop entry.
@import AppKit;
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int actionCount;
#define NX_UI_TRACE(s, kind, index)                                            \
  do {                                                                         \
    if (!strcmp(kind, "action"))                                               \
      ++actionCount;                                                           \
  } while (0)
#define NX_UI_BACKGROUND 1
#ifdef TEST_INPUT_HEADER
#import TEST_INPUT_HEADER
#else
#import "naxus_desktop.m"
#endif

static FILE *responses;
static BOOL useIME;
static NSView<NSTextInputClient> *editor(NSControl *control) {
  id current = control.currentEditor ?: (id)control;
  return [current conformsToProtocol:@protocol(NSTextInputClient)] ? current
                                                                   : nil;
}
static BOOL focused(NSControl *control) {
  id first = control.window.firstResponder;
  return first && (first == control || first == control.currentEditor);
}
static NSString *value(NSControl *control) {
  NSText *text = control.currentEditor;
  return text ? text.string : control.stringValue;
}
static NSDictionary *error(NSString *reason) { return @{@"error" : reason}; }
static void reply(NSDictionary *result) {
  NSData *json = [NSJSONSerialization dataWithJSONObject:result
                                                 options:0
                                                   error:nil];
  if (!json ||
      fprintf(responses, "%.*s\n", (int)json.length, (const char *)json.bytes) <
          0 ||
      fflush(responses))
    exit(1);
}

// Resolve anew after every render. Never retain a part across requests.
static NSArray *matches(NXScreen *screen, NSDictionary *request) {
  NSArray *tags = @[ @"", @"h1", @"p", @"label", @"input", @"button", @"li" ];
  NSMutableArray *found = [NSMutableArray new];
  NSArray *ordered = screen.layoutKeys;
  if (!ordered) {
    // Unstyled views are direct children, in rendering order.
    NSMapTable *keysByControl = [NSMapTable strongToStrongObjectsMapTable];
    for (NXPart *p in screen.parts.allValues)
      if (p.control)
        [keysByControl setObject:p.key forKey:p.control];
    NSMutableArray *keys = [NSMutableArray new];
    for (NSView *view in screen.window.contentView.subviews) {
      id key = [keysByControl objectForKey:view];
      if (key)
        [keys addObject:key];
    }
    ordered = keys;
  }
  for (id key in ordered) {
    NXPart *p = screen.parts[key];
    if (!p.control || p.kind < 1 || p.kind >= (int)tags.count ||
        ![tags[p.kind] isEqual:request[@"selector"]])
      continue;
    if (request[@"name"] && (p.kind == 4 || ![p.text isEqual:request[@"name"]]))
      continue;
    [found addObject:p];
  }
  if (!request[@"index"])
    return found;
  NSUInteger i = [request[@"index"] unsignedIntegerValue];
  return i < found.count ? @[ found[i] ] : @[];
}

static BOOL visible(NSControl *control) {
  return control.window.visible && !control.hiddenOrHasHiddenAncestor &&
         !NSIsEmptyRect(
             NSIntersectionRect(control.bounds, control.visibleRect));
}
static BOOL hittable(NSControl *c) {
  NSRect rect = NSIntersectionRect(c.bounds, c.visibleRect);
  NSPoint point = [c convertPoint:NSMakePoint(NSMidX(rect), NSMidY(rect))
                           toView:nil];
  NSView *root = c.window.contentView;
  NSView *hit = [root hitTest:[root.superview convertPoint:point fromView:nil]];
  return hit && (hit == c || [hit isDescendantOf:c] || hit == c.currentEditor);
}
#import "keyboard.h"

static NSDictionary *inspect(NXPart *part, NSDictionary *request) {
  NSControl *c = part.control;
  NSMutableDictionary *state = [@{
    @"visible" : @(visible(c)),
    @"enabled" : @(c.enabled),
    @"focused" : @(focused(c))
  } mutableCopy];
  if (request[@"checkHit"])
    state[@"hittable"] = @(hittable(c));
  if (part.kind == 4) {
    id<NSTextInputClient> e = editor(c);
    if (useIME)
      state[@"ime"] = @(japanese(c));
    state[@"composing"] = @(e.hasMarkedText);
    if (e && focused(c)) {
      state[@"selection"] =
          @[ @(e.selectedRange.location), @(e.selectedRange.length) ];
      state[@"markedLength"] = @(e.markedRange.length);
      if ([request[@"condition"] isEqual:@"anchorVisible"] && e.hasMarkedText) {
        NSRect screenRect = [e firstRectForCharacterRange:e.markedRange
                                              actualRange:NULL];
        NSRect rect = [c convertRect:[c.window convertRectFromScreen:screenRect]
                            fromView:nil];
        BOOL inside =
            rect.size.height > 0 &&
            NSPointInRect(NSMakePoint(NSMinX(rect), NSMidY(rect)),
                          NSIntersectionRect(c.bounds, c.visibleRect));
        state[@"anchorVisible"] = @(inside);
      }
    }
  }
  if (request[@"text"])
    state[@"equal"] =
        @([(part.kind == 4 ? value(c) : part.text) isEqual:request[@"text"]]);
  return state;
}

static NSDictionary *perform(NXScreen *s, NSDictionary *request) {
  NSString *command = request[@"command"];
  if (s.closing || !s.window)
    return error(@"closed");
  if (interrupted)
    return error(@"external-input");
  if ([command isEqual:@"quit"]) {
    int before = actionCount;
    [s.window performClose:nil];
    if (!s.closing || s.window || s.parts.count || s.outputs.count ||
        s.subscriptions.count || s.pending.count || actionCount != before)
      return error(@"unclean-close");
    return @{@"closed" : @YES};
  }
  if ([command isEqual:@"stats"])
    return @{};
  if ([command isEqual:@"diff"]) {
    static int previous;
    int delta = actionCount - previous;
    previous = actionCount;
    return @{@"actionDelta" : @(delta)};
  }
  if ([command isEqual:@"resize"]) {
    [s.window setContentSize:NSMakeSize([request[@"width"] intValue],
                                        [request[@"height"] intValue])];
    return @{};
  }
  NSArray *found = matches(s, request);
  if ([command isEqual:@"find"]) {
    NSMutableDictionary *result = [@{@"count" : @(found.count)} mutableCopy];
    if (found.count == 1)
      [result addEntriesFromDictionary:inspect(found.firstObject, request)];
    return result;
  }
  if (found.count != 1)
    return error(found.count ? @"ambiguous-element" : @"element-not-found");
  NXPart *part = found.firstObject;
  NSControl *c = part.control;
  if (!visible(c))
    return error(@"hidden");
  if (!c.enabled)
    return error(@"disabled");
  if (!hittable(c))
    return error(@"obscured");
  if ([command isEqual:@"click"] && part.kind == 5) {
    [c performClick:nil];
    return @{};
  }
  if (part.kind != 4)
    return error(@"not-editable");
  if ([command isEqual:@"focus"] || [command isEqual:@"click"]) {
    if (![s.window makeFirstResponder:c] || !focused(c))
      return error(@"focus-failed");
    return @{};
  }
  if (!focused(c))
    return error(@"focus-lost");
  id<NSTextInputClient> e = editor(c);
  if (!e)
    return error(@"no-editor");
  if ([command isEqual:@"press"])
    return press(c, request[@"key"]);
  if (useIME)
    return error(@"synthetic-text-in-ime-mode");
  NSRange implicit = NSMakeRange(NSNotFound, 0);
  NSString *text = request[@"text"];
  if ([command isEqual:@"fill"]) {
    if (e.hasMarkedText)
      return error(@"composing");
    [e insertText:text replacementRange:NSMakeRange(0, value(c).length)];
  } else if ([command isEqual:@"compose"]) {
    [e setMarkedText:text
           selectedRange:NSMakeRange(text.length, 0)
        replacementRange:implicit];
  } else if ([command isEqual:@"commit"] ||
             [command isEqual:@"cancelComposition"]) {
    if (!e.hasMarkedText)
      return error(@"not-composing");
    if ([command isEqual:@"cancelComposition"])
      [e setMarkedText:@""
             selectedRange:NSMakeRange(0, 0)
          replacementRange:implicit];
    else
      [e insertText:text replacementRange:implicit];
  } else
    return error(@"unsupported-command");
  return @{};
}

static void serve(NXScreen *s) {
  reply(@{@"ready" : @YES});
  dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
    char *line = NULL;
    size_t capacity = 0;
    while (getline(&line, &capacity, stdin) > 0) {
      @autoreleasepool {
        NSData *json = [NSData dataWithBytes:line length:strlen(line)];
        NSDictionary *request = [NSJSONSerialization JSONObjectWithData:json
                                                                options:0
                                                                  error:nil];
        dispatch_sync(dispatch_get_main_queue(), ^{
          @try {
            NSMutableDictionary *state = [perform(s, request) mutableCopy];
            state[@"actions"] = @(actionCount);
            state[@"pending"] = @(s.pending.count);
            if (!awaitingKey)
              reply(state);
          } @catch (NSException *exception) {
            reply(error(exception.name));
          }
        });
      }
    }
    free(line);
    dispatch_async(dispatch_get_main_queue(), ^{
      if (!s.closing)
        [s.window performClose:nil];
    });
  });
}
@interface DesktopTest : NSObject
@end
@implementation DesktopTest
+ (void)load {
  @autoreleasepool {
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *note) {
                  (void)note;
                  dispatch_async(dispatch_get_main_queue(), ^{
                    responses = fdopen(atoi(getenv("NX_TEST_PIPE")), "w");
                    if (!responses)
                      exit(1);
                    NXApplication *app = (id)NSApp.delegate;
                    NXScreen *s = app.screens.firstObject;
                    if (!s || !s.window) {
                      reply(error(@"no-window"));
                      exit(1);
                    }
                    useIME = getenv("NX_TEST_IME") != NULL;
                    if (useIME)
                      startIME(s);
                    else
                      serve(s);
                  });
                }];
  }
}
@end
