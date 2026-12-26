// Dispatch to the test window only. No global keyboard or pointer events.
#include "../desktop-city/check.h"
#include <string.h>
static int actions;
#define NX_UI_TRACE(s, kind, index) do { if (!strcmp(kind, "action")) ++actions; } while (0)
#define NX_UI_BACKGROUND 1
#import "naxus_desktop.m"

// Exercise both policies without changing the user's keyboard preferences.
// Choose the application subclass before the SDK creates the singleton.
@interface FocusApplication : NSApplication
@end
@implementation FocusApplication
- (BOOL)isFullKeyboardAccessEnabled { return YES; }
@end
__attribute__((constructor)) static void navigationProbe(void) {
  if (getenv("NX_TEST_BUTTON_TAB")) {
    @autoreleasepool {
      [FocusApplication sharedApplication];
    }
  }
}

static void exercise(NXScreen *s);
static void verifyCopy(NXScreen *s);
static void afterTyping(NXScreen *s, NXFieldEditor *note, int remaining) {
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 20 * NSEC_PER_MSEC),
                 dispatch_get_main_queue(), ^{
    @try {
      if (note.undoManager.groupingLevel && remaining > 0)
        afterTyping(s, note, remaining - 1);
      else
        verifyCopy(s);
    } @catch (NSException *error) {
      fprintf(stderr, "copy test: %s\n", error.reason.UTF8String);
      exit(EXIT_FAILURE);
    }
  });
}

@interface FocusProbe : NSObject
@end
@implementation FocusProbe
+ (void)load {
  @autoreleasepool {
    [NSNotificationCenter.defaultCenter
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil queue:nil usingBlock:^(NSNotification *note) {
          (void)note;
          dispatch_async(dispatch_get_main_queue(), ^{
            @try {
              NXApplication *app = (id)NSApp.delegate;
              exercise(app.screens.firstObject);
            } @catch (NSException *error) {
              fprintf(stderr, "focus test: %s\n", error.reason.UTF8String);
              exit(EXIT_FAILURE);
            }
          });
        }];
  }
}
@end

static void tab(NSWindow *window, BOOL reverse) {
  NSString *key = reverse ? @"\x19" : @"\t";
  for (NSNumber *type in @[@(NSEventTypeKeyDown), @(NSEventTypeKeyUp)])
    [window sendEvent:[NSEvent keyEventWithType:type.unsignedIntegerValue
        location:NSZeroPoint modifierFlags:reverse ? NSEventModifierFlagShift : 0
        timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:window.windowNumber
        context:nil characters:key charactersIgnoringModifiers:key isARepeat:NO keyCode:48]];
}

static id focused(NXScreen *s, NSControl *field) {
  id e = [field isKindOfClass:NXLineInput.class] ? (id)field : field.currentEditor;
  CHECK(e && e == s.window.firstResponder);
  return e;
}
static void traverse(NXScreen *s, NSControl *from, NSControl *to, BOOL back) {
  (void)focused(s, from);
  NSView *v = from;
  for (NSUInteger i = 0; i < s.focusOrder.count; ++i) {
    NSView *next = back ? v.previousValidKeyView : v.nextValidKeyView;
    CHECK(next && next != v);
    tab(s.window, back);
    if (next == to) {
      (void)focused(s, to);
      return;
    }
    CHECK(([next isKindOfClass:NSButton.class] || [next isKindOfClass:NXActionView.class]) && s.window.firstResponder == next);
    v = next;
  }
  CHECK(NO);
}

static void checkText(NXScreen *s, NSString *query, NSString *memo) {
  CHECK([s.focusOrder[0].stringValue isEqual:query]);
  CHECK([s.focusOrder[2].stringValue isEqual:memo]);
  NSString *preview = [NSString stringWithFormat:@"メモ「%@」", memo];
  BOOL foundQuery = NO, foundMemo = NO;
  for (NXPart *p in s.parts.allValues) {
    if ([p.attribute isEqual:query])
      foundQuery = YES;
    if ([p.control.stringValue isEqual:preview])
      foundMemo = YES;
  }
  CHECK(foundQuery && foundMemo);
}
static NSEvent *mouse(NSWindow *w, NSEventType type, NSPoint point) {
  return [NSEvent mouseEventWithType:type location:point modifierFlags:0
      timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber
      context:nil eventNumber:1 clickCount:1 pressure:type == NSEventTypeLeftMouseUp ? 0 : 1];
}

static NSPoint caret(NSTextView *editor, NSUInteger index) {
  NSRect r = [editor firstRectForCharacterRange:NSMakeRange(index, 0) actualRange:NULL];
  CHECK(NSHeight(r) > 0);
  return [editor.window convertPointFromScreen:NSMakePoint(NSMinX(r), NSMidY(r))];
}

static void selectText(NSWindow *window, NSTextView *editor, NSUInteger from, NSUInteger to) {
  NSPoint start = caret(editor, from), end = caret(editor, to);
  CHECK([window.contentView hitTest:start] == editor);
  CHECK([window.contentView hitTest:end] == editor);
  // Synchronous tracking consumes the two queued events in this app.
  [NSApp postEvent:mouse(window, NSEventTypeLeftMouseUp, end) atStart:YES];
  [NSApp postEvent:mouse(window, NSEventTypeLeftMouseDragged, end) atStart:YES];
  [editor mouseDown:mouse(window, NSEventTypeLeftMouseDown, start)];
}

// Model the destination callbacks only. Use real editor selections and a
// private pasteboard, without sending a desktop-wide drag to the Finder.
@interface FocusDrag : NSObject
@property(strong) NXFieldEditor *draggingSource;
@property(strong) NSWindow *draggingDestinationWindow;
@property(strong) NSPasteboard *draggingPasteboard;
@property NSDragOperation draggingSourceOperationMask;
@property NSPoint draggingLocation;
@end
@implementation FocusDrag
@end

static FocusDrag *selectionDrag(NXFieldEditor *source, NSPoint drop) {
  FocusDrag *drag = [FocusDrag new];
  drag.draggingSource = source;
  drag.draggingDestinationWindow = source.window;
  drag.draggingLocation = drop;
  drag.draggingSourceOperationMask = NSDragOperationCopy | NSDragOperationMove;
  drag.draggingPasteboard = [NSPasteboard pasteboardWithUniqueName];
  CHECK([source writeSelectionToPasteboard:drag.draggingPasteboard types:source.writablePasteboardTypes]);
  return drag;
}

static BOOL historyAvailable(id editor, BOOL redo) {
  if ([editor isKindOfClass:NXLineInput.class]) {
    NXEditBuffer *buffer = ((NXLineInput *)editor).row.buffer;
    return (redo ? buffer.future : buffer.past).count != 0;
  }
  NSUndoManager *history = ((NXFieldEditor *)editor).history;
  return redo ? history.canRedo : history.canUndo;
}

static void customSelection(NXScreen *s, NXLineInput *query, NXLineInput *memo) {
  NSRange missing = NSMakeRange(NSNotFound, 0);
  [memo insertText:@"京都 Kyoto" replacementRange:missing];
  [s flush];
  [memo moveToBeginningOfLine:nil];
  [memo moveRightAndModifySelection:nil];
  [memo moveRightAndModifySelection:nil];
  NSRange saved = NSMakeRange(0, 2);
  CHECK(NSEqualRanges(memo.selectedRange, saved));
  traverse(s, memo, query, YES);
  [query setMarkedText:@"きょう" selectedRange:NSMakeRange(3, 0) replacementRange:missing];
  [s.window setContentSize:NSMakeSize(460, 460)];
  CHECK(query.hasMarkedText && !memo.hasMarkedText && NSEqualRanges(memo.selectedRange, saved));
  [query setMarkedText:@"" selectedRange:NSMakeRange(0, 0) replacementRange:missing];
  traverse(s, query, memo, NO);
  [memo setMarkedText:@"おおさか" selectedRange:NSMakeRange(4, 0) replacementRange:missing];
  CHECK(!query.hasMarkedText && memo.hasMarkedText && !actions);
  NSNumber *owner = @(query.part.owner);
  [s send:NXDetach part:nil value:owner];
  CHECK(!query.window && !query.row && !query.target && !query.nextKeyView);
  [query insertText:@"stale" replacementRange:missing];
  [s send:NXAttach part:nil value:owner];
  [s send:NXRender part:nil value:nil];
  CHECK(s.focusOrder.count == 5 && s.focusOrder[0] != query && focused(s, memo) == memo);
  CHECK(memo.hasMarkedText && [memo.stringValue isEqual:@"おおさか Kyoto"]);
  [memo insertText:@"大阪" replacementRange:missing];
  [s flush];
  checkText(s, @"", @"大阪 Kyoto");
  [memo undo:nil];
  [s flush];
  checkText(s, @"", @"京都 Kyoto");
  CHECK(NSEqualRanges(memo.selectedRange, saved) && !actions);
  traverse(s, memo, s.focusOrder[0], YES);
  NXLineInput *replacement = (id)s.focusOrder[0];
  CHECK(!historyAvailable(replacement, NO) && !historyAvailable(replacement, YES));
  [replacement setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0) replacementRange:missing];
  [s.window performClose:nil];
  CHECK(s.closing && !s.window && !s.focusOrder && !s.parts.count && !actions);
  CHECK(!memo.row && !replacement.row && !s.pending.count && !s.subscriptions.count && !s.outputs.count);
  puts("PASS independent selection, composition, detach and close");
  puts("PASS focus");
}

static void exercise(NXScreen *s) {
  CHECK(s.focusOrder.count == 5);
  if (getenv("NX_TEST_BUTTON_TAB")) {
    CHECK(NSApp.fullKeyboardAccessEnabled);
    CHECK([s.focusOrder[1] isKindOfClass:NXActionView.class]);
    CHECK(s.focusOrder[0].nextValidKeyView == s.focusOrder[1]);
    CHECK(s.focusOrder[2].previousValidKeyView == s.focusOrder[1]);
  }
  NSControl *search = s.focusOrder[0], *memo = s.focusOrder[2];
  BOOL custom = s.canvas.stage == 4;
  Class expected = custom ? NXLineInput.class : NSTextField.class;
  CHECK([search isKindOfClass:expected] && [memo isKindOfClass:expected]);
  CHECK(s.window.initialFirstResponder == search);
  for (int i = 0; i < 5; ++i)
    CHECK(s.focusOrder[i].nextKeyView == s.focusOrder[(i + 1) % 5]);
  checkText(s, @"", @"");
  traverse(s, search, memo, NO);
  traverse(s, memo, search, YES);
  traverse(s, search, memo, YES);
  traverse(s, memo, search, NO);
  CHECK(actions == 0);
  // Neither the selection nor composition should migrate on layout.
  id editor = focused(s, search);
  NSRange missing = NSMakeRange(NSNotFound, 0);
  [editor setMarkedText:@"きょう" selectedRange:NSMakeRange(3, 0) replacementRange:missing];
  CHECK([editor hasMarkedText] && !actions);
  [s.window setContentSize:NSMakeSize(535, 490)];
  [s send:NXRender part:nil value:nil];
  CHECK(editor == focused(s, search) && [editor hasMarkedText]);
  int protected = 0;
  for (NSMenuItem *item in [NSApp.mainMenu itemWithTitle:@"編集"].submenu.itemArray)
    if ([@[@"a", @"x", @"c", @"v", @"z"] containsObject:item.keyEquivalent.lowercaseString]) {
      CHECK(![editor validateMenuItem:item]);
      ++protected;
    }
  CHECK(protected == 6);
  [editor setMarkedText:@"" selectedRange:NSMakeRange(0, 0) replacementRange:missing];
  [s flush];
  CHECK(![editor hasMarkedText] && !actions);
  checkText(s, @"", @"");
  // Repro: a two-character undo range used to hit a one-character field.
  [editor insertText:@"京" replacementRange:missing];
  [s flush];
  traverse(s, search, memo, NO);
  id other = focused(s, memo);
  [other insertText:@"大阪" replacementRange:missing];
  [s flush];
  checkText(s, @"京", @"大阪");
  CHECK(actions == 1 && editor != other && historyAvailable(editor, NO) && historyAvailable(other, NO));
  traverse(s, memo, search, YES);
  CHECK(editor == focused(s, search) && historyAvailable(editor, NO));
  [editor undo:nil];
  [s flush];
  checkText(s, @"", @"大阪");
  CHECK(actions == 2 && historyAvailable(editor, YES));
  traverse(s, search, memo, NO);
  [other undo:nil];
  [s flush];
  checkText(s, @"", @"");
  CHECK(actions == 2 && historyAvailable(other, YES));
  traverse(s, memo, search, YES);
  [editor redo:nil];
  [s flush];
  checkText(s, @"京", @"");
  CHECK(actions == 3);
  traverse(s, search, memo, NO);
  [other redo:nil];
  [s flush];
  checkText(s, @"京", @"大阪");
  [s.focusOrder[3] performClick:nil];
  [s flush];
  checkText(s, @"大阪", @"大阪");
  CHECK(actions == 4 && !historyAvailable(editor, NO) && !historyAvailable(editor, YES));
  CHECK(focused(s, memo) == other && historyAvailable(other, NO));
  [other undo:nil];
  [s flush];
  checkText(s, @"大阪", @"");
  CHECK(actions == 4 && historyAvailable(other, YES));
  traverse(s, memo, search, YES);
  [s.focusOrder[4] performClick:nil];
  [s flush];
  checkText(s, @"", @"");
  CHECK(actions == 5 && !historyAvailable(editor, NO) && historyAvailable(other, YES));
  actions = 0;
  puts("PASS isolated history");
  traverse(s, search, memo, NO);
  if (custom) {
    customSelection(s, (id)search, (id)memo);
    return;
  }
  NXFieldEditor *note = focused(s, memo);
  [note insertText:@"京都 Kyoto" replacementRange:missing];
  [s flush];
  checkText(s, @"", @"京都 Kyoto");
  selectText(s.window, note, 0, 2);
  CHECK(NSEqualRanges(note.selectedRange, NSMakeRange(0, 2)));
  [s.window setContentSize:NSMakeSize(460, 460)];
  CHECK(NSEqualRanges(note.selectedRange, NSMakeRange(0, 2)));
  CHECK(actions == 0);
  // A user drop is a later event. Let AppKit close the typing undo group.
  afterTyping(s, note, 49);
}

static void verifyCopy(NXScreen *s) {
  NSTextField *search = (id)s.focusOrder[0], *memo = (id)s.focusOrder[2];
  NXFieldEditor *editor = [(NXInput *)search inputEditor];
  NXFieldEditor *note = focused(s, memo);
  CHECK(!note.undoManager.groupingLevel);
  NXInput *queryField = (id)search, *noteField = (id)memo;
  CHECK([queryField.registeredDraggedTypes containsObject:NSPasteboardTypeString]);
  CHECK([noteField.registeredDraggedTypes containsObject:NSPasteboardTypeString]);
  NSPoint point = [search convertPoint:NSMakePoint(12, 14) toView:nil];
  FocusDrag *drag = selectionDrag(note, point);
  CHECK([queryField draggingEntered:(id)drag] == NSDragOperationCopy);
  CHECK(queryField.dropTarget && focused(s, memo) == note);
  CHECK([queryField draggingUpdated:(id)drag] == NSDragOperationCopy);
  [queryField draggingExited:(id)drag];
  [queryField draggingEnded:(id)drag];
  CHECK(!queryField.dropTarget && focused(s, memo) == note);
  CHECK(NSEqualRanges(note.selectedRange, NSMakeRange(0, 2)));
  checkText(s, @"", @"京都 Kyoto");
  CHECK(!actions && !s.pending.count);
  // Marked text is never a source for the other input.
  [note setMarkedText:@"きょう" selectedRange:NSMakeRange(0, 3)
      replacementRange:NSMakeRange(0, 0)];
  CHECK(note.hasMarkedText && ![queryField prepareForDragOperation:(id)drag]);
  CHECK([queryField draggingEntered:(id)drag] == NSDragOperationNone);
  [note setMarkedText:@"" selectedRange:NSMakeRange(0, 0)
      replacementRange:NSMakeRange(NSNotFound, 0)];
  [s flush];
  note.selectedRange = NSMakeRange(0, 2);
  CHECK(!note.hasMarkedText && !actions);
  checkText(s, @"", @"京都 Kyoto");
  // Out of bounds, no copy operation, foreign destination, or stale payload.
  drag.draggingLocation = NSMakePoint(-5, -5);
  CHECK([queryField draggingEntered:(id)drag] == NSDragOperationNone);
  drag.draggingLocation = point;
  drag.draggingSourceOperationMask = NSDragOperationMove;
  CHECK(![queryField performDragOperation:(id)drag]);
  drag.draggingSourceOperationMask = NSDragOperationCopy;
  drag.draggingDestinationWindow = nil;
  CHECK(![queryField prepareForDragOperation:(id)drag]);
  drag.draggingDestinationWindow = s.window;
  note.selectedRange = NSMakeRange(0, 1);
  CHECK(![queryField performDragOperation:(id)drag]);
  note.selectedRange = NSMakeRange(0, 2);
  CHECK([queryField draggingEntered:(id)drag] == NSDragOperationCopy);
  CHECK([queryField prepareForDragOperation:(id)drag]);
  CHECK([queryField performDragOperation:(id)drag]);
  [drag.draggingPasteboard releaseGlobally];
  [s flush];
  CHECK(!queryField.dropTarget && actions == 1 && focused(s, search) == editor);
  checkText(s, @"京都", @"京都 Kyoto");
  [editor undo:nil];
  [s flush];
  checkText(s, @"", @"京都 Kyoto");
  [editor redo:nil];
  [s flush];
  checkText(s, @"京都", @"京都 Kyoto");
  CHECK(actions == 3);
  // Reverse direction. Dropping inside existing text must not replace it.
  traverse(s, search, memo, NO);
  NSPoint middle = caret(note, 3);
  traverse(s, memo, search, YES);
  editor.selectedRange = NSMakeRange(0, 1);
  drag = selectionDrag(editor, middle);
  CHECK([noteField draggingEntered:(id)drag] == NSDragOperationCopy);
  CHECK([noteField performDragOperation:(id)drag]);
  [drag.draggingPasteboard releaseGlobally];
  [s flush];
  CHECK(actions == 3 && focused(s, memo) == note);
  checkText(s, @"京都", @"京都 京Kyoto");
  [note undo:nil];
  [s flush];
  checkText(s, @"京都", @"京都 Kyoto");
  CHECK(actions == 3 && note.history.canRedo);
  note.selectedRange = NSMakeRange(0, 2);
  puts("PASS copy, cancellation and insertion");
  // Removing a sibling must not disturb the memo's focus or selection.
  CHECK([s.window makeFirstResponder:memo]);
  NXFieldEditor *active = focused(s, memo);
  NSRange saved = active.selectedRange;
  NSControl *oldButton = s.focusOrder[1];
  NSNumber *owner = nil;
  for (NXPart *p in s.parts.allValues)
    if (p.control == search)
      owner = @(p.owner);
  CHECK(owner);
  FocusDrag *stale = selectionDrag(active, point);
  CHECK([queryField draggingEntered:(id)stale] == NSDragOperationCopy);
  [s send:NXDetach part:nil value:owner];
  CHECK(!queryField.dropTarget && ![queryField performDragOperation:(id)stale]);
  [stale.draggingPasteboard releaseGlobally];
  CHECK(!queryField.inputEditor && !editor.history.canUndo && !editor.history.canRedo);
  CHECK(active.history.canRedo && [active.string isEqual:@"京都 Kyoto"]);
  CHECK(!search.window && !search.nextKeyView && !oldButton.nextKeyView);
  CHECK(s.focusOrder.count == 3 && s.focusOrder.firstObject == memo);
  CHECK(focused(s, memo) == active && NSEqualRanges(active.selectedRange, saved));
  [s send:NXAttach part:nil value:owner];
  [s send:NXRender part:nil value:nil];
  CHECK(s.focusOrder.count == 5 && s.focusOrder[0] != search);
  CHECK(focused(s, memo) == active && NSEqualRanges(active.selectedRange, saved));
  traverse(s, memo, (id)s.focusOrder[0], YES);
  NSArray<NSControl *> *controls = s.focusOrder;
  int prior = actions;
  [s.window performClose:nil];
  CHECK(s.closing && !s.window && !s.focusOrder && !s.parts.count);
  CHECK(!s.pending.count && !s.subscriptions.count && !s.outputs.count && actions == prior);
  CHECK(!noteField.inputEditor && !note.history.canUndo && !note.history.canRedo);
  for (NSControl *control in controls)
    CHECK(!control.window && !control.target && !control.nextKeyView && !control.currentEditor);
  puts("PASS focus");
}
