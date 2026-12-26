#import "dock.h"

@interface NXNote (Status)
- (void)show:(NSString *)message;
@end

@implementation NXEditorPane {
  BOOL _resizing;
  CGFloat _origin;
}

- (CGFloat)offset {
#ifdef NX_NOTE_CUSTOM
  return _editor.documentOffset;
#else
  return _editor.enclosingScrollView.contentView.bounds.origin.y;
#endif
}

- (void)setOffset:(CGFloat)y {
#ifdef NX_NOTE_CUSTOM
  _editor.documentOffset = y;
#else
  NSScrollView *scroll = _editor.enclosingScrollView;
  [scroll.contentView scrollToPoint:NSMakePoint(0, y)];
  [scroll reflectScrolledClipView:scroll.contentView];
#endif
}

// Capture before Auto Layout changes the clip view and AppKit recenters it.
- (void)setFrameSize:(NSSize)size {
  if (_editor && !_resizing && !NSEqualSizes(size, self.frame.size)) {
    _origin = self.offset;
    _resizing = YES;
  }
  [super setFrameSize:size];
}

- (void)restoreOrigin {
  if (_resizing) {
    _resizing = NO;
    self.offset = _origin;
  }
}
@end

@implementation NXDockNote {
  NSView *_sidebar;
  NSUndoManager *_history;
  NSSize _joinedMinimum, _joinedMaximum;
  CGFloat _sideWidth;
  BOOL _moving, _visible, _layoutChanged;
}

#ifndef NX_NOTE_CUSTOM
// Keep one undo stack for this document, including while the scroll view
// briefly has no window. The existing open handler clears it on success.
- (NSUndoManager *)undoManagerForTextView:(NSTextView *)view {
  if (!_history)
    _history = [NSUndoManager new];
  return _history;
}

- (NSUndoManager *)windowWillReturnUndoManager:(NSWindow *)window {
  return [self undoManagerForTextView:self.editor];
}

#endif

- (void)start:(BOOL)visible {
  _visible = visible;
  [super start:visible];
  NSWindow *home = self.window;
  home.tabbingMode = NSWindowTabbingModeDisallowed;
  _sidebar = home.contentView;
#ifdef NX_NOTE_CUSTOM
  _pane = self.editor.superview;
#else
  _pane = self.editor.enclosingScrollView.superview;
#endif
  ((NXEditorPane *)_pane).editor = self.editor;
  _sideWidth = NSMinX(_pane.frame);
  _joinedMinimum = NSMakeSize(_sideWidth + 540, home.contentMinSize.height);
  _joinedMaximum = home.contentMaxSize;
  NSView *root = [[NSView alloc] initWithFrame:_sidebar.bounds];
  [_pane removeFromSuperview];
  home.contentView = root;
  [root addSubview:_sidebar];
  [root addSubview:_pane];
  home.contentMinSize = _joinedMinimum;
  [self placePanes];
#ifndef NX_NOTE_CUSTOM
  for (NSNotificationName name in
       @[ NSUndoManagerWillUndoChangeNotification, NSUndoManagerWillRedoChangeNotification ]) {
    [NSNotificationCenter.defaultCenter addObserver:self
                                           selector:@selector(prepareHistory:)
                                               name:name
                                             object:self.editor.undoManager];
  }
#endif
  _primary = [NSButton buttonWithTitle:@"分離" target:self action:@selector(firstButton:)];
  _secondary = [NSButton buttonWithTitle:@"左へ" target:self action:@selector(secondButton:)];
  _primary.refusesFirstResponder = _secondary.refusesFirstResponder = YES;
  NSStackView *buttons = [NSStackView stackViewWithViews:@[ _primary, _secondary ]];
  buttons.orientation = NSUserInterfaceLayoutOrientationHorizontal;
  buttons.spacing = 8;
  buttons.translatesAutoresizingMaskIntoConstraints = NO;
  [_pane addSubview:buttons];
  [NSLayoutConstraint activateConstraints:@[
    [buttons.trailingAnchor constraintEqualToAnchor:_pane.trailingAnchor constant:-16],
    [buttons.topAnchor constraintEqualToAnchor:_pane.topAnchor constant:10]
  ]];
  [home makeFirstResponder:self.editor];
}

#ifndef NX_NOTE_CUSTOM
// A resize can leave TextKit with an incomplete layout outside the viewport.
// Resolve it once before applying an undo/redo that can touch those ranges.
- (void)prepareHistory:(NSNotification *)notification {
  if (!_layoutChanged)
    return;
  NSTextLayoutManager *layout = self.editor.textLayoutManager;
  NSTextRange *range = layout.textContentManager.documentRange;
  if (range)
    [layout ensureLayoutForRange:range];
  _layoutChanged = NO;
}

#endif

- (void)placePanes {
  NSSize size = self.window.contentView.bounds.size;
  CGFloat width = size.width - _sideWidth;
  _sidebar.autoresizingMask = NSViewHeightSizable | (_editorOnLeft ? NSViewMinXMargin : 0);
  _sidebar.frame = NSMakeRect(_editorOnLeft ? width : 0, 0, _sideWidth, size.height);
  _pane.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
  _pane.frame = NSMakeRect(_editorOnLeft ? 0 : _sideWidth, 0, width, size.height);
}

- (void)show:(NSString *)message {
  [super show:message];
  if (_floating) {
    _floating.title = self.window.title;
    _floating.documentEdited = self.window.documentEdited;
    self.window.title = @"ファイル一覧";
    self.window.documentEdited = NO;
  }
}

- (void)firstButton:(id)sender {
  [self moveToWindow:!_floating left:_floating ? YES : _editorOnLeft closing:NO];
}

- (void)secondButton:(id)sender {
  [self moveToWindow:NO left:_floating ? NO : !_editorOnLeft closing:NO];
}

- (void)focusEditor {
  NSWindow *target = self.editor.window;
  if (_visible)
    [target makeKeyAndOrderFront:nil];
  [target makeFirstResponder:self.editor];
}

// The document owns the same pane through all three arrangements.
- (BOOL)moveToWindow:(BOOL)detach left:(BOOL)left closing:(BOOL)closing {
  if (_moving || self.pending || NSApp.modalWindow)
    return NO;
  if (self.editor.hasMarkedText) {
    [self show:@"変換を確定または取り消してから操作してください"];
    return NO;
  }
  _moving = YES;
  _layoutChanged = YES;
  NXEditorPane *pane = (NXEditorPane *)_pane;
  CGFloat offset = pane.offset;
#ifndef NX_NOTE_CUSTOM
  NSTextView *editor = self.editor;
  NSArray<NSValue *> *selection = editor.selectedRanges;
  [editor breakUndoCoalescing];
#endif
  NSWindow *home = self.window;
  if (detach) {
    NSRect box = [home convertRectToScreen:[_pane convertRect:_pane.bounds toView:nil]];
    NSRect list = [home convertRectToScreen:[_sidebar convertRect:_sidebar.bounds toView:nil]];
    _floating =
        [[NSWindow alloc] initWithContentRect:box
                                    styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                                              NSWindowStyleMaskResizable | NSWindowStyleMaskMiniaturizable
                                      backing:NSBackingStoreBuffered
                                        defer:NO];
    _floating.releasedWhenClosed = NO;
    _floating.restorable = NO;
    _floating.tabbingMode = NSWindowTabbingModeDisallowed;
    _floating.contentMinSize = NSMakeSize(_joinedMinimum.width - _sideWidth, _joinedMinimum.height);
    _floating.delegate = self;
    [home makeFirstResponder:nil];
    [_pane removeFromSuperview];
    _floating.contentView = _pane;
    _sidebar.autoresizingMask = NSViewHeightSizable;
    [_sidebar setFrameOrigin:NSZeroPoint];
    home.contentMinSize = NSMakeSize(_sideWidth, _joinedMinimum.height);
    home.contentMaxSize = NSMakeSize(_sideWidth, _joinedMaximum.height);
    [home setFrame:[home frameRectForContentRect:list] display:YES];
  } else {
    _editorOnLeft = left;
    if (_floating) {
      NSWindow *panel = _floating;
      [panel makeFirstResponder:nil];
      NSRect joined = [home contentRectForFrameRect:home.frame];
      CGFloat width = NSWidth(_pane.frame);
      if (left)
        joined.origin.x -= width;
      joined.size.width += width;
      NSScreen *screen = home.screen ?: NSScreen.mainScreen;
      NSRect safe = screen.visibleFrame;
      NSRect frame = [home frameRectForContentRect:joined];
      frame.size.width = MIN(NSWidth(safe), NSWidth(frame));
      frame.origin.x = MAX(NSMinX(safe), MIN(NSMinX(frame), NSMaxX(safe) - NSWidth(frame)));
      panel.contentView = nil;
      panel.delegate = nil;
      _floating = nil;
      home.contentMaxSize = _joinedMaximum;
      home.contentMinSize = _joinedMinimum;
      [home setFrame:frame display:YES];
      [home.contentView addSubview:_pane];
      if (!closing)
        [panel close];
    }
    [self placePanes];
  }
  _primary.title = _floating ? @"左に戻す" : @"分離";
  _secondary.title = _floating ? @"右に戻す" : (_editorOnLeft ? @"右へ" : @"左へ");
  [_pane layoutSubtreeIfNeeded];
  [(NXEditorPane *)_pane restoreOrigin];
  [self focusEditor];
#ifndef NX_NOTE_CUSTOM
  if (![selection isEqualToArray:editor.selectedRanges])
    editor.selectedRanges = selection;
#endif
  pane.offset = offset;
  [self show:nil];
  [self.rows refresh];
  _moving = NO;
  return YES;
}

- (void)request:(id)sender {
  if (_floating && NSApp.keyWindow == _floating && [sender isKindOfClass:NSMenuItem.class] &&
      [[sender keyEquivalent] isEqual:@"w"]) {
    [_floating performClose:nil];
    return;
  }
  [super request:sender];
}

- (BOOL)windowShouldClose:(NSWindow *)sender {
  if (_floating && sender == _floating)
    return [self moveToWindow:NO left:_editorOnLeft closing:YES];
  return [super windowShouldClose:sender];
}

- (void)windowDidResize:(NSNotification *)notification {
  if (notification.object == self.window)
    [super windowDidResize:notification];
  if (notification.object == self.editor.window) {
    _layoutChanged = YES;
    [_pane layoutSubtreeIfNeeded];
    [(NXEditorPane *)_pane restoreOrigin];
  }
}

- (void)windowDidChangeBackingProperties:(NSNotification *)notification {
  if (notification.object == self.window)
    [super windowDidChangeBackingProperties:notification];
  if (notification.object == self.editor.window) {
    _layoutChanged = YES;
    self.editor.needsDisplay = YES;
  }
}

- (Command)next {
  // A row in the list window may have triggered the last open. Restore
  // editing after the file operation or cancellation, only once per command.
  if (_floating)
    [self focusEditor];
  return [super next];
}

- (void)shutdown {
  NSWindow *panel = _floating;
  panel.delegate = nil;
  _primary.target = _secondary.target = nil;
  [super shutdown];
  [panel close];
  _floating = nil;
  [_history removeAllActions];
}
@end
