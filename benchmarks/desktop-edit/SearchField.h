#import "SearchLine.h"
@interface SearchField : NSControl <NSTextInputClient>
@property(strong) SearchLine *row;
@property(strong) NSColor *textColor, *backgroundColor;
@property BOOL drawsBackground;
@property(strong) NSPasteboard *clipboard;
@end
#define NX_UI_COMPARISON_INPUT ((Class)SearchField.class)
#import "naxus_desktop.m"

@interface SearchField () <NXEditing>
@end
@implementation SearchField {
  EditBuffer *edit;
  BOOL focused;
}
@synthesize font = _font, target = _target, action = _action;
- (instancetype)initWithFrame:(NSRect)frame {
  if ((self = [super initWithFrame:frame])) {
    _row = [SearchLine new];
    edit = _row.buffer;
    self.wantsLayer = YES;
    [self.layer addSublayer:_row.image];
    [self.layer addSublayer:_row.caret];
    CABasicAnimation *blink =
        [CABasicAnimation animationWithKeyPath:@"opacity"];
    blink.fromValue = @1;
    blink.toValue = @0;
    blink.duration = 0.55;
    blink.autoreverses = YES;
    blink.repeatCount = HUGE_VALF;
    [_row.caret addAnimation:blink forKey:@"blink"];
    self.layer.cornerRadius = 5;
    self.layer.borderWidth = 1;
  }
  return self;
}
- (NSSize)fittingSize {
  return NSMakeSize(100, 32);
}
- (BOOL)acceptsFirstResponder {
  return edit != nil;
}
- (BOOL)becomeFirstResponder {
  focused = YES;
  [self refresh];
  return YES;
}
- (BOOL)resignFirstResponder {
  focused = NO;
  if (self.hasMarkedText) {
    [self unmarkText];
    [self.inputContext discardMarkedText];
  }
  [self refresh];
  return YES;
}
- (void)disconnectInput {
#ifdef MANUAL
  fprintf(stderr, "detach marked=%lu actions=%d\n", edit.marked.length,
          actions);
#endif
  [edit reset:@""];
  edit = nil;
  [self.inputContext discardMarkedText];
  if (self.window.firstResponder == self)
    [self.window makeFirstResponder:nil];
  [_row.image removeFromSuperlayer];
  [_row.caret removeFromSuperlayer];
  _row = nil;
}
- (void)refresh {
  if (!edit || !self.window)
    return;
  self.layer.borderColor =
      (focused ? NSColor.systemBlueColor : NSColor.separatorColor).CGColor;
  self.layer.backgroundColor = _backgroundColor.CGColor;
  _row.font = self.font;
  _row.ink = _textColor;
  _row.paper = _backgroundColor;
  [_row show:self.bounds.size
       scale:self.window.backingScaleFactor
       focus:focused];
  [self.inputContext invalidateCharacterCoordinates];
}
- (void)setFrameSize:(NSSize)size {
  [super setFrameSize:size];
  [self refresh];
}
- (void)viewDidChangeBackingProperties {
  [super viewDidChangeBackingProperties];
  [self refresh];
}
- (NSString *)stringValue {
  return edit.text ?: @"";
}
- (BOOL)applyModel:(NSString *)text {
  if (!edit || self.hasMarkedText)
    return NO;
  [edit reset:text];
  [self refresh];
  return YES;
}
- (void)publish:(BOOL)changed {
  [self refresh];
  if (changed && self.target)
    [self sendAction:self.action to:self.target];
#ifdef MANUAL
  fprintf(
      stderr,
      "input length=%lu marked=%lu selection=%lu+%lu published=%d actions=%d\n",
      edit.text.length, edit.marked.length, edit.selection.location,
      edit.selection.length, changed, actions);
#endif
}
- (BOOL)hasMarkedText {
  return edit.marked.length > 0;
}
- (NSRange)markedRange {
  return edit ? edit.marked : NSMakeRange(NSNotFound, 0);
}
- (NSRange)selectedRange {
  return edit.selection;
}
- (NSArray *)validAttributesForMarkedText {
  return @[];
}
- (void)setMarkedText:(id)value
        selectedRange:(NSRange)s
     replacementRange:(NSRange)r {
  [self publish:[edit replace:r with:plain(value) mark:YES selection:s]];
}
- (void)insertText:(id)value replacementRange:(NSRange)r {
  [self publish:[edit replace:r
                         with:plain(value)
                         mark:NO
                    selection:NSMakeRange(0, 0)]];
}
- (void)unmarkText {
  [self publish:[edit finish]];
}
- (NSAttributedString *)attributedSubstringForProposedRange:(NSRange)r
                                                actualRange:
                                                    (NSRangePointer)actual {
  if (!edit || r.location > edit.text.length)
    return nil;
  r = clipped(r, edit.text.length);
  if (actual)
    *actual = r;
  return [[NSAttributedString alloc]
      initWithString:[edit.text substringWithRange:r]
          attributes:@{NSFontAttributeName : self.font}];
}
- (NSRect)firstRectForCharacterRange:(NSRange)r
                         actualRange:(NSRangePointer)actual {
  r = clipped(r, edit.text.length);
  if (actual)
    *actual = r;
  NSRect rect = [self.window convertRectToScreen:[self convertRect:[_row rect:r]
                                                            toView:nil]];
#ifdef MANUAL
  fprintf(stderr, "IME range=%lu+%lu screen=%.1f,%.1f width=%.1f scroll=%.1f\n",
          r.location, r.length, rect.origin.x, rect.origin.y, rect.size.width,
          edit.scroll);
#endif
  return rect;
}
- (NSUInteger)characterIndexForPoint:(NSPoint)screen {
  NSPoint p = [self convertPoint:[self.window convertPointFromScreen:screen]
                        fromView:nil];
  return [_row indexAt:p.x];
}
- (void)mouseDown:(NSEvent *)event {
  [self.window makeFirstResponder:self];
  if (self.hasMarkedText) {
    [self unmarkText];
    [self.inputContext discardMarkedText];
  }
  if (event.clickCount >= 2) {
    [self selectAll:nil];
    return;
  }
  [edit move:[_row indexAt:[self convertPoint:event.locationInWindow
                                     fromView:nil]
                               .x]
      extend:(event.modifierFlags & NSEventModifierFlagShift) != 0];
  [self refresh];
}
- (void)mouseDragged:(NSEvent *)event {
  if (self.hasMarkedText)
    return;
  [edit move:[_row indexAt:[self convertPoint:event.locationInWindow
                                     fromView:nil]
                               .x]
      extend:YES];
  [self refresh];
}
- (void)keyDown:(NSEvent *)event {
  [self interpretKeyEvents:@[ event ]];
}
- (void)doCommandBySelector:(SEL)cmd {
  if (self.hasMarkedText) {
    if (cmd == @selector(cancelOperation:)) {
      [self insertText:@"" replacementRange:edit.marked];
      [self.inputContext discardMarkedText];
    }
    return;
  }
  [super doCommandBySelector:cmd];
}
- (void)insertTab:(id)sender {
  (void)sender;
  [self.window selectNextKeyView:self];
}
- (void)insertBacktab:(id)sender {
  (void)sender;
  [self.window selectPreviousKeyView:self];
}
- (NSUInteger)step:(BOOL)right {
  NSUInteger i = edit.cursor;
  if (right)
    return i < edit.text.length
               ? NSMaxRange([edit.text
                     rangeOfComposedCharacterSequenceAtIndex:i])
               : i;
  return i ? [edit.text rangeOfComposedCharacterSequenceAtIndex:i - 1].location
           : 0;
}
- (void)moveRight:(id)sender {
  (void)sender;
  [edit move:edit.selection.length ? NSMaxRange(edit.selection)
                                   : [self step:YES]
      extend:NO];
  [self refresh];
}
- (void)moveLeft:(id)sender {
  (void)sender;
  [edit move:edit.selection.length ? edit.selection.location : [self step:NO]
      extend:NO];
  [self refresh];
}
- (void)moveLeftAndModifySelection:(id)sender {
  (void)sender;
  [edit move:[self step:NO] extend:YES];
  [self refresh];
}
- (void)moveRightAndModifySelection:(id)sender {
  (void)sender;
  [edit move:[self step:YES] extend:YES];
  [self refresh];
}
- (void)moveToBeginningOfLine:(id)sender {
  (void)sender;
  [edit move:0 extend:NO];
  [self refresh];
}
- (void)moveToEndOfLine:(id)sender {
  (void)sender;
  [edit move:edit.text.length extend:NO];
  [self refresh];
}
- (void)erase:(BOOL)forward {
  NSRange r = edit.selection;
  if (!r.length) {
    NSUInteger i = [self step:forward];
    r = NSUnionRange(r, NSMakeRange(i, 0));
  }
  if (r.length)
    [self insertText:@"" replacementRange:r];
}
- (void)deleteBackward:(id)sender {
  (void)sender;
  [self erase:NO];
}
- (void)deleteForward:(id)sender {
  (void)sender;
  [self erase:YES];
}
- (BOOL)validateMenuItem:(NSMenuItem *)item {
  if (!edit || self.hasMarkedText)
    return NO;
  if (item.action == @selector(undo:))
    return edit.past.count > 0;
  if (item.action == @selector(redo:))
    return edit.future.count > 0;
  if (item.action == @selector(copy:) || item.action == @selector(cut:))
    return edit.selection.length > 0;
  return YES;
}
- (void)undo:(id)sender {
  (void)sender;
  if ([edit restore:NO])
    [self publish:YES];
}
- (void)redo:(id)sender {
  (void)sender;
  if ([edit restore:YES])
    [self publish:YES];
}
- (void)selectAll:(id)sender {
  (void)sender;
  if (!edit || self.hasMarkedText)
    return;
  [edit move:0 extend:NO];
  [edit move:edit.text.length extend:YES];
  [self refresh];
}
- (NSPasteboard *)board {
  return _clipboard ?: NSPasteboard.generalPasteboard;
}
- (void)copy:(id)sender {
  (void)sender;
  if (!edit.selection.length || self.hasMarkedText)
    return;
  [self.board clearContents];
  [self.board setString:[edit.text substringWithRange:edit.selection]
                forType:NSPasteboardTypeString];
}
- (void)cut:(id)sender {
  if (!edit.selection.length || self.hasMarkedText)
    return;
  [self copy:sender];
  [self erase:NO];
}
- (void)paste:(id)sender {
  (void)sender;
  if (!edit || self.hasMarkedText)
    return;
  NSString *value = [self.board stringForType:NSPasteboardTypeString];
  if (value)
    [self insertText:value replacementRange:edit.selection];
}
@end
