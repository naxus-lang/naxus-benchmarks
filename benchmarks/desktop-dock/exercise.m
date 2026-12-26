#import "dock.h"

// No activation, shared clipboard, or real dialogs. Drive the same actions
// and Naxus command loop with this process's two newly created documents.
static NSString *const first = @"01 京都.txt";
static NSString *const second = @"02 大阪.txt";

static void pump(BOOL (^condition)(void)) {
  NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:6];
  while (!condition()) {
    CHECK(deadline.timeIntervalSinceNow > 0);
    [NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode
                        beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
  }
}

static void press(NSButton *button) {
  NSView *root = button.window.contentView;
  [root layoutSubtreeIfNeeded];
  NSRect frame = [button convertRect:button.bounds toView:root];
  CHECK(!NSIsEmptyRect(frame) && NSContainsRect(root.bounds, frame));
  NSView *hit = [root hitTest:NSMakePoint(NSMidX(frame), NSMidY(frame))];
  CHECK(hit == button || [hit isDescendantOf:button]);
  CHECK([button sendAction:button.action to:button.target]);
}

@interface DockTrial : NXDockNote
@end

@implementation DockTrial {
  NSUInteger _step, _questions;
  Decision _answer;
  NSTextView *_original;
  NSUndoManager *_stack;
  NSString *_saved, *_draft;
  NSRange _range;
  CGFloat _offset;
}

- (void)start:(BOOL)visible {
  CHECK(!visible);
  _saved = [@"" stringByPaddingToLength:2400 withString:@"京都の街を歩きます。\n" startingAtIndex:0];
  NSURL *docs = [NSURL fileURLWithPath:@"documents" isDirectory:YES].absoluteURL;
  CHECK([NSFileManager.defaultManager createDirectoryAtURL:docs
                               withIntermediateDirectories:NO
                                                attributes:nil
                                                     error:NULL]);
  CHECK([_saved writeToURL:[docs URLByAppendingPathComponent:first]
                atomically:YES
                  encoding:NSUTF8StringEncoding
                     error:NULL]);
  CHECK([@"大阪" writeToURL:[docs URLByAppendingPathComponent:second]
                 atomically:YES
                   encoding:NSUTF8StringEncoding
                      error:NULL]);
  [super start:NO];
  _original = self.editor;
  _stack = _original.undoManager;
  CHECK(_stack && self.window.undoManager == _stack);
}

- (Decision)confirm {
  ++_questions;
  return _answer;
}

- (void)checkPane:(BOOL)detached left:(BOOL)left {
  NSWindow *host = detached ? self.floating : self.window;
  CHECK(host && (self.floating != nil) == detached && self.editorOnLeft == left);
  if (self.editor.textLayoutManager)
    CHECK(self.editor.textLayoutManager.textContentManager);
  CHECK(self.editor == _original && self.pane.window == host && self.editor.window == host);
  CHECK(self.rows.window == self.window && host.firstResponder == self.editor);
  CHECK(self.editor.undoManager == _stack && host.undoManager == _stack);
  CHECK(self.editor.undoManager.canUndo);
  CHECK([self.document.lastPathComponent isEqual:first]);
  CHECK([self.editor.string isEqual:_draft] && host.documentEdited);
  CHECK(NSEqualRanges(self.editor.selectedRange, _range));
  if (fabs(self.editor.enclosingScrollView.contentView.bounds.origin.y - _offset) > 0.5)
    fprintf(stderr, "scroll detached=%d left=%d expected=%.1f actual=%.1f\n", detached, left, _offset,
            self.editor.enclosingScrollView.contentView.bounds.origin.y);
  CHECK(fabs(self.editor.enclosingScrollView.contentView.bounds.origin.y - _offset) <= 0.5);
  CHECK([self.rows.names[self.rows.selected] isEqual:first]);
  CHECK(!self.pending);
  if (detached) {
    CHECK(!self.window.documentEdited && [self.window.title isEqual:@"ファイル一覧"]);
    CHECK([host.title containsString:first]);
  } else {
    NSView *root = self.window.contentView;
    NSScrollView *scroll = self.rows.enclosingScrollView;
    NSRect list = [scroll convertRect:scroll.bounds toView:root];
    NSRect pane = self.pane.frame;
    CHECK(NSContainsRect(root.bounds, pane) && !NSIntersectsRect(list, pane));
    CHECK(left ? NSMaxX(pane) <= NSMinX(list) : NSMaxX(list) <= NSMinX(pane));
  }
}

- (void)checkHistory {
  CHECK(self.editor.textLayoutManager.textContentManager);
  CHECK([self.editor tryToPerform:@selector(undo:) with:nil]);
  CHECK(self.editor.textLayoutManager.textContentManager);
  CHECK([self.editor.string isEqual:_saved] && !self.editor.window.documentEdited);
  CHECK([self.editor tryToPerform:@selector(redo:) with:nil]);
  CHECK([self.editor.string isEqual:_draft] && self.editor.window.documentEdited);
  self.editor.selectedRange = _range;
  NSScrollView *scroll = self.editor.enclosingScrollView;
  [scroll.contentView scrollToPoint:NSMakePoint(0, _offset)];
  [scroll reflectScrolledClipView:scroll.contentView];
}

- (void)checkGeometry {
  NSWindow *host = self.editor.window;
  NSRect initial = host.frame;
  [host setContentSize:host.contentMinSize];
  [host.contentView layoutSubtreeIfNeeded];
  NSStackView *buttons = (NSStackView *)self.primary.superview;
  CHECK(NSContainsRect(self.pane.bounds, buttons.frame));
  for (NSView *v in self.pane.subviews) {
    if (v != buttons && [v isKindOfClass:NSStackView.class])
      CHECK(!NSIntersectsRect(v.frame, buttons.frame));
  }
  CHECK(self.editor.enclosingScrollView.contentSize.height > 100);
  [self checkPane:self.floating != nil left:self.editorOnLeft];
  CHECK([self.editor.string isEqual:_draft] && self.editor.window.documentEdited);
  CHECK(self.editor.window.firstResponder == self.editor);
  CHECK(NSEqualRanges(self.editor.selectedRange, _range));
  [host setFrame:initial display:NO];
  [host.contentView layoutSubtreeIfNeeded];
  [self checkPane:self.floating != nil left:self.editorOnLeft];
}

- (void)checkDisplays {
  NSWindow *panel = self.floating;
  NSRect initial = panel.frame;
  for (NSScreen *screen in NSScreen.screens) {
    NSRect visible = screen.visibleFrame;
    NSPoint center = NSMakePoint(NSMidX(visible), NSMidY(visible));
    [panel setFrameOrigin:NSMakePoint(center.x - NSWidth(initial) / 2, center.y - NSHeight(initial) / 2)];
    CHECK(NSPointInRect(center, panel.frame));
    [self windowDidChangeBackingProperties:[NSNotification
        notificationWithName:NSWindowDidChangeBackingPropertiesNotification object:panel]];
    [self checkPane:YES left:NO];
    CHECK(panel.screen == screen && panel.backingScaleFactor == screen.backingScaleFactor);
    printf("hidden window moved: target scale %g, window scale %g, screen matched %d\n",
           screen.backingScaleFactor, panel.backingScaleFactor, panel.screen == screen);
  }
  [panel setFrame:initial display:NO];
}

- (void)movePane {
  [self.editor insertText:@"追記" replacementRange:NSMakeRange(0, 0)];
  [self.editor breakUndoCoalescing];
  _draft = [self.editor.string copy];
  _range = NSMakeRange(302, 3);
  self.editor.selectedRange = _range;
  [self.editor scrollRangeToVisible:_range];
  _offset = self.editor.enclosingScrollView.contentView.bounds.origin.y;
  CHECK(_offset > 0);
  [self checkPane:NO left:NO];
  [self checkGeometry];
  press(self.primary);
  [self checkPane:YES left:NO];
  [self checkGeometry];
  [self checkDisplays];
  NSUInteger generation = self.received;
  [self.directory refresh];
  pump(^BOOL {
    return self.received > generation;
  });
  [self checkHistory];
  [self checkPane:YES left:NO];

  NSUInteger prior = self.received;
  [self.directory refresh];
  pump(^BOOL {
    return self.received > prior;
  });
  [self checkPane:YES left:NO];
  press(self.primary);
  [self checkPane:NO left:YES];
  [self checkGeometry];
  [self checkHistory];
  press(self.secondary);
  [self checkPane:NO left:NO];
  press(self.secondary);
  [self checkPane:NO left:YES];
  press(self.primary);
  [self checkPane:YES left:YES];
  NSWindow *previous = self.floating;
  [previous performClose:nil];
  CHECK(!previous.delegate && !previous.visible);
  [self checkPane:NO left:YES];
  CHECK(_questions == 0);

  for (int i = 0; i < 5; ++i) {
    @autoreleasepool {
      press(self.primary);
      [self checkPane:YES left:self.editorOnLeft];
      press(self.secondary);
      [self checkPane:NO left:NO];
    }
  }
  [self checkHistory];
  press(self.primary);
  [self checkPane:YES left:NO];
}

- (void)composition {
  NSTextView *view = self.editor;
  [view setMarkedText:@"おおさか" selectedRange:NSMakeRange(4, 0) replacementRange:NSMakeRange(0, 0)];
  CHECK(view.hasMarkedText);
  NSRange range = view.markedRange;
  NSWindow *panel = self.floating;
  press(self.secondary);
  CHECK(self.floating == panel && view.hasMarkedText);
  CHECK(![self windowShouldClose:panel]);
  CHECK(!self.pending && NSEqualRanges(range, view.markedRange));
  [view insertText:@"大阪" replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(!view.hasMarkedText && [view.string isEqual:@"大阪大阪"]);
  press(self.secondary);
  CHECK(!self.floating && [view.string isEqual:@"大阪大阪"]);
  [view setMarkedText:@"きょう" selectedRange:NSMakeRange(3, 0) replacementRange:NSMakeRange(0, 0)];
  press(self.primary);
  press(self.secondary);
  CHECK(!self.floating && !self.editorOnLeft && view.hasMarkedText);
  [view insertText:@"" replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(!view.hasMarkedText && [view.string isEqual:@"大阪大阪"]);
}

- (void)waitForCommand {
  @try {
    switch (_step++) {
    case 0: {
      pump(^BOOL {
        return self.received > 0;
      });
      CHECK(self.rows.count == 2);
      self.rows.openFile(first);
      break;
    }
    case 1:
      [self movePane];
      _answer = Cancel;
      self.rows.openFile(second);
      break;
    case 2:
      CHECK(_questions == 1);
      [self checkPane:YES left:NO];
      _answer = SaveFirst;
      self.rows.openFile(second);
      break;
    case 3: {
      CHECK(_questions == 2 && self.floating && [self.editor.string isEqual:@"大阪"]);
      CHECK(self.editor.window.firstResponder == self.editor && !_stack.canUndo);
      NSString *file = [NSString stringWithContentsOfURL:[self.folder URLByAppendingPathComponent:first]
                                                encoding:NSUTF8StringEncoding
                                                   error:NULL];
      CHECK([file isEqual:_draft]);
      [self composition];
      press(self.primary);
      _answer = Cancel;
      CHECK([self applicationShouldTerminate:NSApp] == NSTerminateCancel);
      break;
    }
    case 4:
      CHECK(_questions == 3 && self.floating && [self.editor.string isEqual:@"大阪大阪"]);
      _answer = SaveFirst;
      CHECK(![self windowShouldClose:self.window]);
      break;
    default:
      CHECK(NO);
    }
    CHECK(self.pending == (_step < 4 ? Open : Close));
  } @catch (NSException *exception) {
    fprintf(stderr, "dock exception at step %lu (%s)\n", _step, exception.name.UTF8String);
    exit(EXIT_FAILURE);
  }
}

- (void)shutdown {
  CHECK(_step == 5 && _questions == 4);
  CHECK([[NSString stringWithContentsOfURL:self.document encoding:NSUTF8StringEncoding
                                     error:NULL] isEqual:@"大阪大阪"]);
  NSWindow *panel = self.floating;
  [super shutdown];
  CHECK(!panel.delegate && !panel.visible && !self.window.delegate && !self.editor.delegate);
  CHECK(!self.floating && !self.primary.target && !self.secondary.target && !_stack.canUndo);
  CHECK(!self.rows.openFile && liveSurfaces == 0);
  puts("desktop-dock OK: detach, left/right, close, focus, scroll, undo, IME, save, quit");
}
@end
NXNote *makeTrial(void) { return [DockTrial new]; }
