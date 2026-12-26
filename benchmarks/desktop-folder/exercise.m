#import "folder.h"

// Coordinate reads at the point where a completed snapshot would be delivered.
// Only the worker waits on a semaphore. The editor continues to run on the main thread.
@interface Gate : NSObject
@property(atomic) BOOL pause, waiting;
@property(atomic) NSUInteger scans;
@property(nonatomic, strong) dispatch_semaphore_t resume;
@end
@implementation Gate
@end

static void pump(BOOL (^condition)(void)) {
  NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:8];
  while (!condition()) {
    if (deadline.timeIntervalSinceNow < 0) {
      fputs("Timed out waiting for directory delivery\n", stderr);
      exit(EXIT_FAILURE);
    }
    [NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode
                        beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
  }
}

static void writeText(NSURL *url, NSString *text) {
  NSData *bytes = [text dataUsingEncoding:NSUTF8StringEncoding];
  CHECK([bytes writeToURL:url options:NSDataWritingWithoutOverwriting error:NULL]);
}

static NSEvent *mouse(NXFileRows *rows, NSInteger row, NSEventType type) {
  NSPoint p = NSMakePoint(54, row * RowHeight + 12);
  CHECK(NSPointInRect(p, rows.visibleRect));
  NSView *root = rows.window.contentView;
  CHECK([root hitTest:[rows convertPoint:p toView:root]] == rows);
  return [NSEvent mouseEventWithType:type
                            location:[rows convertPoint:p toView:nil]
                       modifierFlags:0
                           timestamp:NSProcessInfo.processInfo.systemUptime
                        windowNumber:rows.window.windowNumber
                             context:nil
                         eventNumber:1
                          clickCount:1
                            pressure:1];
}

static NSString *const kyoto = @"01 京都.txt";
static NSString *const osaka = @"02 大阪.TXT";
static NSString *const saveAs = @"03 保存先.txt";

// Reproduce fractional AppKit coverage at both ends independently of
// whether the current device provides elastic scrolling.
@interface EdgeRows : NXFileRows
@property NSRect region;
@end
@implementation EdgeRows
- (NSRect)visibleRect {
  return _region;
}
@end

static void checkEdgePixels(NSView *parent) {
  EdgeRows *probe = [[EdgeRows alloc] initWithFrame:NSMakeRect(0, 0, 230, 3 * RowHeight)];
  if (parent)
    [parent addSubview:probe];
  probe.names = @[ @"a.txt", @"b.txt", @"c.txt" ];
  probe.count = 3;
  CGFloat height = probe.count * RowHeight;
  int scale = MAX(1, probe.window.backingScaleFactor);
  CGFloat pixel = 1.0 / scale;
  NSView *viewport = probe.subviews.firstObject;
  CHECK(viewport);
  probe.region = NSMakeRect(0, height - 35, 230, 35 + pixel / 4);
  [probe refresh];
  CHECK(probe.first == 1 && probe.end == 3);
  CHECK(NSMaxY(viewport.frame) == height && NSMinY(viewport.frame) == height - 35);
  probe.region = NSMakeRect(0, -pixel / 4, 230, 35 + pixel / 2);
  [probe refresh];
  CHECK(probe.first == 0 && probe.end == 2);
  CHECK(NSMinY(viewport.frame) == 0 && NSMaxY(viewport.frame) == 35 + pixel);
  probe.region = NSMakeRect(0, -40, 230, height + 80);
  [probe refresh];
  CHECK(probe.first == 0 && probe.end == 3 && NSHeight(viewport.frame) == height);
  probe.region = NSMakeRect(0, height + 1, 230, 12);
  [probe refresh];
  CHECK(probe.first == probe.end && !viewport.layer.contents);
  probe.region = NSMakeRect(0, -24, 230, 10);
  [probe refresh];
  CHECK(probe.first == probe.end && !viewport.layer.contents);
  probe.region = NSMakeRect(0, height - pixel / 4, 230, pixel);
  [probe refresh];
  CHECK(probe.first == 2 && probe.end == 3);
  CHECK(NSHeight(viewport.frame) == pixel && viewport.layer.contents);
  probe.names = @[];
  probe.count = 0;
  [probe refresh];
  CHECK(!viewport.layer.contents && probe.first == probe.end);
  printf("edge clipping OK: scale %d, bottom, top, outside, return, empty\n", scale);
  [probe disconnect];
  [probe removeFromSuperview];
}

@interface NXFolderTrial : NXFolderNote
@end

@implementation NXFolderTrial {
  Gate *_gate;
  NSUInteger _step;
  Decision _decision;
  NSString *_draft, *_required;
  NSRange _selection;
  CGFloat _offset;
  NSURL *_missing;
  BOOL _stopped;
}

- (ReadNames)reader {
  Gate *gate = _gate;
  return ^NSArray *(NSURL *url) {
    CHECK(!NSThread.isMainThread);
    NSArray *snapshot = readNames(url);
    gate.scans++;
    if (gate.pause) {
      gate.pause = NO;
      gate.waiting = YES;
      CHECK(dispatch_semaphore_wait(gate.resume, dispatch_time(DISPATCH_TIME_NOW, 12 * NSEC_PER_SEC)) ==
            0);
      gate.waiting = NO;
    }
    return snapshot;
  };
}

- (void)update:(NSArray<NSString *> *)names {
  CHECK(NSThread.isMainThread && !_stopped);
  if (_required)
    CHECK([names containsObject:_required]);
  [super update:names];
}

- (void)start:(BOOL)visible {
  CHECK(!visible);
  _gate = [Gate new];
  _gate.resume = dispatch_semaphore_create(0);
  NSFileManager *fm = NSFileManager.defaultManager;
  NSURL *docs = [NSURL fileURLWithPath:@"documents" isDirectory:YES].absoluteURL;
  CHECK([fm createDirectoryAtURL:docs withIntermediateDirectories:NO attributes:nil error:NULL]);
  NSString *longText = [@"" stringByPaddingToLength:2400
                                         withString:@"歩いて駅まで向かいます。\n"
                                    startingAtIndex:0];
  writeText([docs URLByAppendingPathComponent:kyoto], longText);
  writeText([docs URLByAppendingPathComponent:osaka], @"大阪\n");
  for (int i = 10; i < 60; ++i)
    writeText([docs URLByAppendingPathComponent:[NSString stringWithFormat:@"%d.txt", i]], @"文書");
  writeText([docs URLByAppendingPathComponent:@".hidden.txt"], @"非表示");
  writeText([docs URLByAppendingPathComponent:@"other.md"], @"別形式");
  CHECK([fm createDirectoryAtURL:[docs URLByAppendingPathComponent:@"nested.txt"]
      withIntermediateDirectories:NO
                       attributes:nil
                            error:NULL]);
  CHECK([fm createSymbolicLinkAtURL:[docs URLByAppendingPathComponent:@"link.txt"]
                 withDestinationURL:[docs URLByAppendingPathComponent:kyoto]
                              error:NULL]);
  [super start:NO];
  [self.window.contentView layoutSubtreeIfNeeded];
}

- (NSURL *)choose:(Command)command {
  if (command == SaveAs)
    return [self.folder URLByAppendingPathComponent:saveAs];
  return [super choose:command];
}

- (Decision)confirm {
  CHECK(self.window.documentEdited);
  return _decision;
}

- (void)click:(NSString *)name {
  NSInteger row = [self.rows.names indexOfObject:name];
  CHECK(row != NSNotFound);
  [self.rows mouseDown:mouse(self.rows, row, NSEventTypeLeftMouseDown)];
  [self.rows mouseUp:mouse(self.rows, row, NSEventTypeLeftMouseUp)];
}

- (void)pauseScan {
  _gate.pause = YES;
  [self.directory refresh];
  pump(^BOOL {
    return self->_gate.waiting;
  });
}

- (void)releaseScan {
  CHECK(_gate.waiting);
  NSUInteger previous = self.received;
  dispatch_semaphore_signal(_gate.resume);
  pump(^BOOL {
    return self.received > previous;
  });
}

- (void)refresh {
  NSUInteger previous = self.received;
  [self.directory refresh];
  pump(^BOOL {
    return self.received > previous;
  });
}

- (void)saveState {
  _draft = [self.editor.string copy];
  _selection = self.editor.selectedRange;
  _offset = self.editor.enclosingScrollView.contentView.bounds.origin.y;
}

- (void)checkState {
  CHECK(self.window.firstResponder == self.editor);
  CHECK([self.editor.string isEqual:_draft]);
  CHECK(NSEqualRanges(self.editor.selectedRange, _selection));
  CHECK(self.editor.enclosingScrollView.contentView.bounds.origin.y == _offset);
}

- (void)composition {
  CHECK([self.document.lastPathComponent isEqual:kyoto] && self.rows.selected == 0);
  // No explicit refresh: exercise the real automatic timer.
  _gate.pause = YES;
  writeText([self.folder URLByAppendingPathComponent:@"00 新着.txt"], @"新着");
  pump(^BOOL {
    return self->_gate.waiting;
  });
  NSTextView *editor = self.editor;
  [editor setMarkedText:@"きょうと" selectedRange:NSMakeRange(4, 0) replacementRange:NSMakeRange(0, 0)];
  CHECK(editor.hasMarkedText);
  NSRange mark = editor.markedRange;
  [self click:osaka];
  CHECK(!self.pending && editor.hasMarkedText);
  [editor scrollRangeToVisible:NSMakeRange(editor.string.length - 1, 1)];
  [self saveState];
  CHECK(_offset > 0);
  [self releaseScan];
  [self checkState];
  CHECK(editor.hasMarkedText && NSEqualRanges(editor.markedRange, mark));
  CHECK(self.rows.selected == 1 && self.rows.count == 53);
  [editor insertText:@"京都" replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(!editor.hasMarkedText && [editor.string hasPrefix:@"京都歩いて"]);
  CHECK(self.window.documentEdited && editor.undoManager.canUndo);
  editor.selectedRange = NSMakeRange(0, 2);
  [self saveState];
}

- (void)coalescing {
  NXFileRows *rows = self.rows;
  NSClipView *clip = rows.enclosingScrollView.contentView;
  [clip scrollToPoint:NSMakePoint(0, 12 * RowHeight + 3)];
  [rows.enclosingScrollView reflectScrolledClipView:clip];
  CHECK(rows.first == 12 && rows.end < rows.count);
  NSString *top = rows.names[rows.first];
  NSUInteger scans = _gate.scans;
  [self pauseScan];
  _required = @"00A 追加.txt";
  writeText([self.folder URLByAppendingPathComponent:_required], @"追記");
  for (int i = 0; i < 5; i++)
    [self.directory refresh];
  [self releaseScan];
  CHECK(_gate.scans == scans + 2);
  CHECK(rows.first == 13 && [rows.names[rows.first] isEqual:top]);
  CHECK(NSMinY(clip.bounds) == 13 * RowHeight + 3);
  _required = nil;
  [self checkState];
  [clip scrollToPoint:NSZeroPoint];
  [rows.enclosingScrollView reflectScrolledClipView:clip];
  NSInteger old = [rows.names indexOfObject:osaka];
  [rows mouseDown:mouse(rows, old, NSEventTypeLeftMouseDown)];
  writeText([self.folder URLByAppendingPathComponent:@"01A 別の文書.txt"], @"別");
  [self refresh];
  [rows mouseUp:mouse(rows, old, NSEventTypeLeftMouseUp)];
  CHECK(!self.pending && ![rows.names[old] isEqual:osaka]);
  [self checkState];
  NSInteger built = rows.generated;
  [self refresh];
  CHECK(rows.generated == built);
}

- (void)scrollEdges {
  NXFileRows *rows = self.rows;
  NSScrollView *scroll = rows.enclosingScrollView;
  NSClipView *clip = scroll.contentView;
  NSInteger count = rows.count;
  NSView *viewport = rows.subviews.firstObject;
  [self saveState];
  for (int pass = 0; pass < 3; ++pass) {
    CGFloat last = NSHeight(rows.frame) - NSHeight(clip.bounds);
    CHECK(last > 0);
    for (NSNumber *offset in @[ @0, @0.25, @(last - 0.25), @(last), @(last + 0.25) ]) {
      [clip scrollToPoint:NSMakePoint(0, offset.doubleValue)];
      [scroll reflectScrolledClipView:clip];
      [rows refresh];
      CHECK(rows.first >= 0 && rows.first < rows.end && rows.end <= count);
      CHECK(NSMinY(viewport.frame) >= 0 && NSMaxY(viewport.frame) <= count * RowHeight);
      CHECK(viewport.layer.contents);
    }
    CHECK(rows.end == count);
    (void)mouse(rows, count - 1, NSEventTypeLeftMouseDown);
    NSURL *lastFile = [self.folder URLByAppendingPathComponent:rows.names.lastObject];
    NSURL *moved = [NSURL fileURLWithPath:@"moving.txt"].absoluteURL;
    NSFileManager *fm = NSFileManager.defaultManager;
    CHECK([fm moveItemAtURL:lastFile toURL:moved error:NULL]);
    [self refresh];
    CHECK(rows.count == count - 1 && rows.end == count - 1);
    CHECK(NSMaxY(viewport.frame) <= (count - 1) * RowHeight);
    (void)mouse(rows, count - 2, NSEventTypeLeftMouseDown);
    CHECK([fm moveItemAtURL:moved toURL:lastFile error:NULL]);
    [self refresh];
    CHECK(rows.count == count);
    [clip scrollToPoint:NSZeroPoint];
    [scroll reflectScrolledClipView:clip];
    [rows refresh];
    CHECK(rows.first == 0 && NSMinY(viewport.frame) == 0);
    [self checkState];
    CHECK(self.window.documentEdited);
  }
  puts("scroll OK: three round trips with removal and restore at the last row");
}

- (void)unavailable {
  NSFileManager *fm = NSFileManager.defaultManager;
  NSURL *stash = [NSURL fileURLWithPath:@"aside" isDirectory:YES].absoluteURL;
  CHECK([fm moveItemAtURL:self.folder toURL:stash error:NULL]);
  [self.directory refresh];
  pump(^BOOL {
    return [self.summary.stringValue hasPrefix:@"一覧を取得できません"];
  });
  CHECK(self.rows.count == 55);
  [self checkState];
  CHECK([fm createDirectoryAtURL:self.folder withIntermediateDirectories:NO attributes:nil error:NULL]);
  [self refresh];
  CHECK(self.rows.count == 0 && self.rows.hidden && self.rows.selected == -1);
  CHECK(!self.rows.subviews.firstObject.layer.contents);
  [self checkState];
  CHECK([fm moveItemAtURL:self.folder toURL:[NSURL fileURLWithPath:@"empty" isDirectory:YES] error:NULL]);
  CHECK([fm moveItemAtURL:stash toURL:self.folder error:NULL]);
  [self refresh];
  CHECK(self.rows.count == 55 && !self.rows.hidden);
  CHECK([self.rows.names[self.rows.selected] isEqual:osaka]);
  [self checkState];
}

- (void)waitForCommand {
  @try {
    switch (_step++) {
    case 0: {
      pump(^BOOL {
        return self.received > 0;
      });
      CHECK(self.rows.count == 52 && self.rows.selected == -1);
      checkEdgePixels(nil);
      checkEdgePixels(self.window.contentView);
      CHECK(self.rows.end > 0 && self.rows.end < self.rows.count);
      for (NSValue *size in @[
             [NSValue valueWithSize:self.window.contentMinSize],
             [NSValue valueWithSize:NSMakeSize(966, 568)]
           ]) {
        [self.window setContentSize:size.sizeValue];
        [self.window.contentView layoutSubtreeIfNeeded];
        NSScrollView *list = self.rows.enclosingScrollView;
        NSScrollView *text = self.editor.enclosingScrollView;
        CHECK(NSMaxX([list convertRect:list.bounds toView:nil]) <= NSMinX([text convertRect:text.bounds
                                                                                     toView:nil]));
        CHECK(text.contentSize.height > 100);
        (void)mouse(self.rows, 0, NSEventTypeLeftMouseDown);
      }
      [self click:kyoto];
      break;
    }
    case 1:
      [self composition];
      _decision = Cancel;
      [self click:osaka];
      break;
    case 2:
      [self checkState];
      CHECK(self.window.documentEdited && self.editor.undoManager.canUndo);
      [self coalescing];
      [self pauseScan];
      _decision = SaveFirst;
      [self click:osaka];
      break;
    case 3: {
      CHECK([self.editor.string isEqual:@"大阪\n"] && !self.editor.undoManager.canUndo);
      NSString *saved = [NSString stringWithContentsOfURL:[self.folder URLByAppendingPathComponent:kyoto]
                                                 encoding:NSUTF8StringEncoding
                                                    error:NULL];
      CHECK([saved isEqual:_draft]);
      [self.editor insertText:@"追記" replacementRange:NSMakeRange(0, 0)];
      [self saveState];
      [self releaseScan];
      [self checkState];
      [self scrollEdges];
      [self unavailable];
      _missing = [self.folder URLByAppendingPathComponent:kyoto];
      CHECK([NSFileManager.defaultManager moveItemAtURL:_missing
                                                  toURL:[NSURL fileURLWithPath:@"gone.txt"]
                                                  error:NULL]);
      _decision = Discard;
      [self click:kyoto];
      break;
    }
    case 4:
      [self checkState];
      CHECK([self.document.lastPathComponent isEqual:osaka] && self.window.documentEdited);
      [self refresh];
      CHECK(self.rows.count == 54 && [self.rows.names[self.rows.selected] isEqual:osaka]);
      [self enqueue:SaveAs];
      break;
    case 5: {
      pump(^BOOL {
        return [self.rows.names containsObject:saveAs];
      });
      CHECK([self.document.lastPathComponent isEqual:saveAs] && !self.window.documentEdited);
      CHECK(self.rows.count == 55 && [self.rows.names[self.rows.selected] isEqual:saveAs]);
      [self click:saveAs];
      CHECK(!self.pending);
      [self checkState];
      [self.editor insertText:@"終了直前" replacementRange:NSMakeRange(0, 0)];
      [self pauseScan];
      _decision = Discard;
      CHECK(![self windowShouldClose:self.window]);
      break;
    }
    default:
      CHECK(NO);
    }
    CHECK(self.pending == (_step == 6 ? Close : (_step == 5 ? SaveAs : Open)));
  } @catch (NSException *exception) {
    fprintf(stderr, "folder trial exception at step %lu (%s)\n", _step, exception.name.UTF8String);
    exit(EXIT_FAILURE);
  }
}

- (void)shutdown {
  CHECK(_step == 6 && _gate.waiting);
  _stopped = YES;
  dispatch_semaphore_signal(_gate.resume);
  [super shutdown];
  __block BOOL drained = NO;
  dispatch_async(dispatch_get_main_queue(), ^{
    drained = YES;
  });
  pump(^BOOL {
    return drained;
  });
  CHECK(!_gate.waiting && !self.rows.openFile && !self.window.delegate && !self.editor.delegate);
  CHECK(liveSurfaces == 0);
  puts("desktop-folder OK: timer, IME, scroll, coalescing, stale click, cancel, switch, missing, save "
       "as, close");
}
@end

NXNote *makeTrial(void) { return [NXFolderTrial new]; }
