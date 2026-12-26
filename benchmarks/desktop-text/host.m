#import "layout.h"

static void emit(NSString *kind, NSDictionary *data) {
  static NSUInteger seq;
  NSMutableDictionary *event = [data mutableCopy];
  event[@"event"] = kind;
  event[@"n"] = @(++seq);
  NSData *json = [NSJSONSerialization dataWithJSONObject:event options:0 error:NULL];
  if (!json)
    abort();
  fwrite(json.bytes, 1, json.length, stdout);
  putchar('\n');
  fflush(stdout);
}

// Only observe calls on this editor. AppKit owns every mutation and all key handling.
@interface Editor : NSTextView <NSTextViewDelegate>
@property(copy) NSString *committed;
@property NSUInteger depth;
@property BOOL observing;
- (void)record:(NSString *)kind;
- (void)sample:(NSString *)label;
@end

@implementation Editor
- (NSDictionary *)state {
  return @{
    @"text" : self.string,
    @"selected" : interval(self.selectedRange),
    @"marked" : self.hasMarkedText ? interval(self.markedRange) : NSNull.null,
    @"committed" : self.committed,
    @"depth" : @(self.depth),
    @"source" : self.inputContext.selectedKeyboardInputSource ?: @"",
    @"focus" : @(self.window.firstResponder == self),
    @"key" : @(self.window.keyWindow),
    @"scale" : @(self.window.backingScaleFactor)
  };
}
- (void)record:(NSString *)kind {
  if (self.observing)
    emit(kind, self.state);
}
- (void)publish {
  if (!self.observing || self.depth || self.hasMarkedText || [self.committed isEqual:self.string])
    return;
  self.committed = self.string;
  [self record:@"publish"];
}
- (void)textDidChange:(NSNotification *)notification {
  (void)notification;
  [self record:@"change"];
  [self publish];
}
- (void)textViewDidChangeSelection:(NSNotification *)notification {
  (void)notification;
  [self record:@"selection"];
}
// Calls from outside the probe. The OS does not identify the caller or expose the candidate panel here.
- (NSRect)firstRectForCharacterRange:(NSRange)range actualRange:(NSRangePointer)actual {
  NSRange resolved = NSMakeRange(NSNotFound, 0);
  NSRect screen = [super firstRectForCharacterRange:range actualRange:actual ? &resolved : NULL];
  if (actual)
    *actual = resolved;
  if (self.observing) {
    NSMutableDictionary *d = [self.state mutableCopy];
    d[@"requested"] = interval(range);
    d[@"actual"] = actual ? interval(*actual) : NSNull.null;
    d[@"screen"] = rectValues(screen);
    NSRect win = [self.window convertRectFromScreen:screen];
    d[@"window"] = rectValues(win);
    d[@"view"] = rectValues([self convertRect:win fromView:nil]);
    d[@"viewport"] = rectValues(self.visibleRect);
    emit(@"query", d);
  }
  return screen;
}
- (void)sample:(NSString *)label {
  NSRange requested =
      self.hasMarkedText ? self.markedRange : NSMakeRange(self.selectedRange.location, 0);
  NSRange actual = NSMakeRange(NSNotFound, 0);
  NSRect screen = [super firstRectForCharacterRange:requested actualRange:&actual];
  NSMutableDictionary *d = [self.state mutableCopy];
  d[@"label"] = label;
  d[@"requested"] = interval(requested);
  d[@"actual"] = interval(actual);
  d[@"rect"] = coordinates(self, screen);
  d[@"affinity"] = self.selectionAffinity == NSSelectionAffinityUpstream ? @"up" : @"down";
  emit(@"sample", d);
}
- (void)finishCall:(NSString *)kind {
  self.depth--;
  [self record:kind];
  if (!self.depth && self.observing) {
    [self publish];
    [self sample:kind];
  }
}
- (void)setMarkedText:(id)value selectedRange:(NSRange)selected replacementRange:(NSRange)replacement {
  self.depth++;
  [super setMarkedText:value selectedRange:selected replacementRange:replacement];
  [self finishCall:@"mark"];
}
- (void)insertText:(id)value replacementRange:(NSRange)replacement {
  self.depth++;
  [super insertText:value replacementRange:replacement];
  [self finishCall:@"insert"];
}
- (void)unmarkText {
  self.depth++;
  [super unmarkText];
  [self finishCall:@"unmark"];
}
@end

@interface Trial : NSObject <NSWindowDelegate>
@property(strong) NSWindow *window;
@property(strong) NSScrollView *scroll;
@property(strong) Editor *editor;
@property(copy) NSString *sentence, *destination;
@property NSInteger narrow, size;
@property BOOL manual;
@end

@implementation Trial
- (void)open {
  NSWindow *w = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 620, 244)
                                            styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
                                              backing:NSBackingStoreBuffered
                                                defer:NO];
  w.releasedWhenClosed = NO;
  w.title = self.manual ? @"Naxus M31.3 — 日本語 IME" : @"Naxus M31.3 — 自動検査";
  self.window = w;
  w.delegate = self;
  [w center];
  NSTextField *title = [NSTextField labelWithString:@"日英混在文の編集"];
  title.font = [NSFont boldSystemFontOfSize:18];
  title.frame = NSMakeRect(24, 190, 550, 28);
  [w.contentView addSubview:title];
  NSTextField *guide =
      [NSTextField wrappingLabelWithString:@"1　「きょうと」を変換し、候補一覧で「京都」を確定\n"
                                            "2　「あ」を入力し、未確定のまま Esc で取り消す\n"
                                            "3　Shift ＋ ← を 2 回押して「京都」を選択\n"
                                            "4　「おおさか」を変換し、候補一覧で「大阪」を確定\n\n"
                                            "候補の位置と重複を確認し、左上の赤いボタンで終了"];
  guide.frame = NSMakeRect(232, 40, 378, 134);
  [w.contentView addSubview:guide];
  NSTextField *warning = [NSTextField
      labelWithString:@"試験用の入力欄です。本文と変換経過を記録します。試験語だけを入力してください。"];
  warning.textColor = NSColor.secondaryLabelColor;
  warning.frame = NSMakeRect(24, 14, 580, 22);
  [w.contentView addSubview:warning];
  self.scroll = [[NSScrollView alloc] initWithFrame:NSMakeRect(24, 66, self.narrow + 16, 108)];
  self.scroll.borderType = NSNoBorder;
  [w.contentView addSubview:self.scroll];
  Editor *v = [[Editor alloc] initUsingTextLayoutManager:NO];
  self.editor = v;
  v.richText = NO;
  v.automaticSpellingCorrectionEnabled = NO;
  v.continuousSpellCheckingEnabled = NO;
  v.automaticTextReplacementEnabled = NO;
  v.automaticTextCompletionEnabled = NO;
  v.font = [NSFont systemFontOfSize:self.size];
  v.textContainerInset = NSMakeSize(8, 8);
  v.textContainer.lineFragmentPadding = 0;
  v.textContainer.widthTracksTextView = YES;
  v.horizontallyResizable = NO;
  v.verticallyResizable = YES;
  v.minSize = self.scroll.contentSize;
  v.maxSize = NSMakeSize(CGFLOAT_MAX, CGFLOAT_MAX);
  v.frame = NSMakeRect(0, 0, self.narrow + 16, 108);
  self.scroll.documentView = v;
  v.delegate = v;
  [w makeFirstResponder:v];
  if (self.manual) {
    [w makeKeyAndOrderFront:nil];
    [NSApp activate];
  }
}
- (void)prepare:(NSString *)text width:(NSInteger)width position:(NSUInteger)pos {
  Editor *v = self.editor;
  v.observing = NO;
  [self.scroll setFrameSize:NSMakeSize(width + 16, 108)];
  [v setFrameSize:NSMakeSize(width + 16, 108)];
  v.string = text;
  v.font = [NSFont systemFontOfSize:self.size];
  v.committed = text;
  [v.layoutManager ensureLayoutForTextContainer:v.textContainer];
  [v sizeToFit];
  v.selectedRange = NSMakeRange(pos, 0);
  [v scrollPoint:NSZeroPoint];
  emit(@"layout", @{
    @"lines" : lines(v),
    @"text" : text,
    @"width" : @(v.textContainer.size.width),
    @"font" : v.font.fontName,
    @"size" : @(v.font.pointSize),
    @"origin" : @[ @(v.textContainerOrigin.x), @(v.textContainerOrigin.y) ],
    @"padding" : @(v.textContainer.lineFragmentPadding),
    @"scale" : @(self.window.backingScaleFactor)
  });
  v.observing = YES;
}
- (void)geometry:(NSInteger)width {
  [self prepare:self.sentence width:width position:0];
  Editor *v = self.editor;
  for (NSDictionary *line in lines(v)) {
    NSUInteger start = [line[@"range"][0] unsignedIntegerValue];
    if (start) {
      [v setSelectedRange:NSMakeRange(start, 0) affinity:NSSelectionAffinityUpstream stillSelecting:NO];
      [v sample:@"end"];
    }
    [v setSelectedRange:NSMakeRange(start, 0) affinity:NSSelectionAffinityDownstream stillSelecting:NO];
    [v sample:@"start"];
  }
  v.selectedRange = NSMakeRange(v.string.length, 0);
  [v sample:@"last"];
  v.selectedRange = NSMakeRange(3, 17);
  [v sample:@"span"];
  emit(@"span",
       @{@"rects" : selectionRects(v), @"value" : [v.string substringWithRange:v.selectedRange]});
  [v insertText:@"京都 Kyoto " replacementRange:NSMakeRange(NSNotFound, 0)];
  [v sample:@"replaced"];
}
- (void)setupIME {
  NSString *body = [@[ self.sentence, self.sentence, self.destination ] componentsJoinedByString:@"\n"];
  NSRange gap = [body rangeOfString:@"  "];
  if (gap.location == NSNotFound)
    abort();
  NSUInteger pos = gap.location + 1;
  [self prepare:body width:self.narrow position:pos];
  [self.editor sample:@"beforeScroll"];
  [self.editor scrollRangeToVisible:self.editor.selectedRange];
  [self.editor scrollPoint:NSMakePoint(0, NSHeight(self.editor.bounds))];
  [self.editor sample:@"ready"];
}
- (void)simulate {
  Editor *v = self.editor;
  NSRange implicit = NSMakeRange(NSNotFound, 0);
  [v setMarkedText:@"きょうと" selectedRange:NSMakeRange(4, 0) replacementRange:implicit];
  [v setMarkedText:@"京都" selectedRange:NSMakeRange(0, 2) replacementRange:implicit];
  [v insertText:@"京都" replacementRange:implicit];
  [v setMarkedText:@"あ" selectedRange:NSMakeRange(1, 0) replacementRange:implicit];
  [v insertText:@"" replacementRange:implicit];
  [v sample:@"cancelled"];
  [v moveLeftAndModifySelection:nil];
  [v moveLeftAndModifySelection:nil];
  [v sample:@"selected"];
  [v setMarkedText:@"おおさか" selectedRange:NSMakeRange(4, 0) replacementRange:implicit];
  [v setMarkedText:@"大阪" selectedRange:NSMakeRange(0, 2) replacementRange:implicit];
  [v insertText:@"大阪" replacementRange:implicit];
  [v sample:@"done"];
}
- (void)windowWillClose:(NSNotification *)note {
  (void)note;
  [self.editor record:@"close"];
  self.editor.observing = NO;
  if (self.manual) {
    [NSApp stop:nil];
    [NSApp postEvent:[NSEvent otherEventWithType:NSEventTypeApplicationDefined
                                        location:NSZeroPoint
                                   modifierFlags:0
                                       timestamp:0
                                    windowNumber:0
                                         context:nil
                                         subtype:0
                                           data1:0
                                           data2:0]
             atStart:YES];
  }
}
@end

int nx_text(const char *sentence, const char *destination, int narrow, int wide, int size) {
  @autoreleasepool {
    Trial *trial = [Trial new];
    trial.sentence = @(sentence);
    trial.destination = @(destination);
    trial.narrow = narrow;
    trial.size = size;
    trial.manual = [NSProcessInfo.processInfo.environment[@"NX_MANUAL"] isEqual:@"1"];
    emit(@"begin", @{@"mode" : trial.manual ? @"manual" : @"auto"});
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:trial.manual ? NSApplicationActivationPolicyRegular
                                            : NSApplicationActivationPolicyAccessory];
    [NSApp finishLaunching];
    [trial open];
    if (!trial.manual) {
      [trial geometry:narrow];
      [trial geometry:wide];
    }
    [trial setupIME];
    if (trial.manual) {
      [NSApp run];
    } else {
      [trial simulate];
      [trial.window close];
    }
    trial.editor.delegate = nil;
    trial.window.delegate = nil;
    emit(@"exit", @{});
  }
  return 0;
}
