// Linked only into the two automatic trials. The ordinary binary has no test driver.
#import "note.h"
#include <signal.h>
#include <sys/resource.h>

#define CHECK(expr)                                                                                      \
  do {                                                                                                   \
    if (!(expr)) {                                                                                       \
      fprintf(stderr, "desktop-files check failed at line %d: %s\n", __LINE__, #expr);                   \
      exit(EXIT_FAILURE);                                                                                \
    }                                                                                                    \
  } while (0)

static NSString *const sample = @"京都\r\n大阪と𠮷野\n";
static NSString *const draft = @"京都\r\n大阪と𠮷野\n京都";
static NSData *utf8(NSString *text) { return [text dataUsingEncoding:NSUTF8StringEncoding]; }

@interface NXExercise : NXNote
@end

@implementation NXExercise {
  NSURL *_folder, *_source, *_copy, *_badUTF8, *_nul, *_empty, *_backup;
  NSURL *_choice;
  Decision _decision;
  unsigned _step, _questions, _panels;
  BOOL _limit, _failedWrite;
  struct rlimit _savedLimit;
  void (*_handler)(int);
}

- (NSURL *)fixture:(NSString *)name bytes:(NSData *)bytes {
  NSURL *url = [_folder URLByAppendingPathComponent:name];
  if (bytes)
    CHECK([bytes writeToURL:url options:NSDataWritingWithoutOverwriting error:NULL]);
  return url;
}

- (void)setup {
  _folder = [NSURL fileURLWithPath:NSUUID.UUID.UUIDString isDirectory:YES].absoluteURL;
  CHECK([NSFileManager.defaultManager createDirectoryAtURL:_folder
                               withIntermediateDirectories:NO
                                                attributes:nil
                                                     error:NULL]);
  _source = [self fixture:@"元 文書.txt" bytes:utf8(sample)];
  _copy = [self fixture:@"保存先.txt" bytes:nil];
  _backup = [self fixture:@"別名.txt" bytes:nil];
  _badUTF8 = [self fixture:@"bad.txt" bytes:[NSData dataWithBytes:"abc\xff" length:4]];
  _nul = [self fixture:@"nul.txt" bytes:[NSData dataWithBytes:"ab\0cd" length:5]];
  _empty = [self fixture:@"empty.txt" bytes:NSData.data];
}

- (Decision)confirm {
  ++_questions;
  return _decision;
}

- (NSURL *)choose:(Command)command {
  ++_panels;
  return _choice;
}

// Restrict only this test process, only across the real Naxus replacement call.
// A short write and EFBIG must leave the original and the draft intact.
- (BOOL)prepare:(Command)command {
  BOOL ready = [super prepare:command];
  if (ready && _limit) {
    CHECK(command == Save);
    CHECK(getrlimit(RLIMIT_FSIZE, &_savedLimit) == 0);
    _handler = signal(SIGXFSZ, SIG_IGN);
    CHECK(_handler != SIG_ERR);
    struct rlimit shortWrite = _savedLimit;
    shortWrite.rlim_cur = 3;
    CHECK(setrlimit(RLIMIT_FSIZE, &shortWrite) == 0);
  }
  return ready;
}

- (void)finish:(Command)command error:(int)error {
  if (_limit) {
    CHECK(setrlimit(RLIMIT_FSIZE, &_savedLimit) == 0);
    CHECK(signal(SIGXFSZ, _handler) != SIG_ERR);
    _limit = NO;
    CHECK(error != 0);
    _failedWrite = YES;
  }
  [super finish:command error:error];
}

- (void)checkDraft {
  CHECK([self.editor.string isEqual:draft]);
  CHECK(self.window.documentEdited && self.editor.undoManager.canUndo);
  CHECK([self.document isEqual:_source]);
  CHECK(NSEqualRanges(self.editor.selectedRange, NSMakeRange(0, 2)));
  CHECK([[NSData dataWithContentsOfURL:_source] isEqual:utf8(sample)]);
}

- (void)copyAndPaste {
  NSTextView *view = self.editor;
  NSPasteboard *board = NSPasteboard.pasteboardWithUniqueName;
  view.selectedRange = NSMakeRange(0, 2);
  CHECK([view writeSelectionToPasteboard:board types:view.writablePasteboardTypes]);
  CHECK([[board stringForType:NSPasteboardTypeString] isEqual:@"京都"]);
  view.selectedRange = NSMakeRange(view.string.length, 0);
  CHECK([view readSelectionFromPasteboard:board]);
  [board releaseGlobally];
  CHECK([view.string isEqual:draft]);
  CHECK(self.window.documentEdited);
  CHECK(view.undoManager.canUndo);
  [view breakUndoCoalescing];
  CHECK([view tryToPerform:@selector(undo:) with:nil]);
  CHECK([view.string isEqual:sample]);
  CHECK([self.status.stringValue isEqual:@"変更なし"]);
  CHECK(!self.window.documentEdited);
  CHECK([view tryToPerform:@selector(redo:) with:nil]);
  view.selectedRange = NSMakeRange(0, 2);
  [self checkDraft];
}

- (void)checkCleanup {
  NSArray *entries = [NSFileManager.defaultManager contentsOfDirectoryAtPath:_folder.path error:NULL];
  CHECK(entries.count);
  for (NSString *name in entries)
    CHECK(![name hasPrefix:@".naxus-"]);
}

- (void)shortcut:(NSString *)key code:(unsigned short)code {
  NSEventModifierFlags modifiers = NSEventModifierFlagCommand;
  if (![key isEqual:key.lowercaseString])
    modifiers |= NSEventModifierFlagShift;
  NSEvent *event = [NSEvent keyEventWithType:NSEventTypeKeyDown
                                    location:NSZeroPoint
                               modifierFlags:modifiers
                                   timestamp:NSProcessInfo.processInfo.systemUptime
                                windowNumber:self.window.windowNumber
                                     context:nil
                                  characters:key
                 charactersIgnoringModifiers:key
                                   isARepeat:NO
                                     keyCode:code];
  CHECK([NSApp.mainMenu performKeyEquivalent:event]);
}

- (void)checkComposition {
  NSTextView *view = self.editor;
  [view setMarkedText:@"おおさか"
         selectedRange:NSMakeRange(4, 0)
      replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(view.hasMarkedText);
  [self shortcut:@"s" code:1];
  [self shortcut:@"o" code:31];
  CHECK(![self windowShouldClose:self.window]);
  CHECK(!self.pending && view.hasMarkedText && !self.document);
  [view insertText:@"新規" replacementRange:NSMakeRange(NSNotFound, 0)];
  CHECK(!view.hasMarkedText && [view.string isEqual:@"新規"]);
}

- (Command)step {
  NSTextView *view = self.editor;
  _choice = nil;
  _decision = Cancel;
  switch (_step++) {
  case 0:
    [self setup];
    CHECK(!self.document && !self.window.documentEdited);
    [self checkComposition];
    CHECK(self.window.documentEdited);
    _decision = SaveFirst; // Cancel the save panel during close.
    return Close;
  case 1:
    CHECK(_questions == 1 && _panels == 1 && !self.document);
    CHECK([view.string isEqual:@"新規"] && self.window.documentEdited);
    _decision = Discard;
    _choice = _source;
    return Open;
  case 2:
    CHECK([view.string isEqual:sample]);
    CHECK([self.status.stringValue isEqual:@"開きました"]);
    CHECK(!self.window.documentEdited);
    CHECK(!view.undoManager.canUndo);
    [self copyAndPaste];
    return Open; // Cancel the unsaved changes question.
  case 3:
    CHECK(_questions == 3 && _panels == 2);
    [self checkDraft];
    _decision = Discard; // Cancel the subsequent open panel.
    return Open;
  case 4:
    [self checkDraft];
    return SaveAs; // Cancel the save panel.
  case 5:
    [self checkDraft];
    _choice = _badUTF8;
    _decision = Discard;
    return Open;
  case 6:
    [self checkDraft];
    CHECK([self.status.stringValue hasPrefix:@"開けません"]);
    _choice = _nul;
    _decision = Discard;
    return Open;
  case 7:
    [self checkDraft];
    CHECK([self.status.stringValue hasPrefix:@"開けません"]);
    _choice = _backup; // Missing.
    _decision = Discard;
    return Open;
  case 8:
    [self checkDraft];
    CHECK([self.status.stringValue hasPrefix:@"通常"]);
    _decision = SaveFirst;
    _limit = YES;
    return Close;
  case 9:
    CHECK(_failedWrite && [self.status.stringValue hasPrefix:@"保存できません"]);
    [self checkDraft];
    [self checkCleanup];
    return Close; // Cancel closing.
  case 10:
    [self checkDraft];
    _choice = _copy;
    return SaveAs;
  case 11:
    CHECK([self.document isEqual:_copy] && !self.window.documentEdited);
    CHECK([[NSData dataWithContentsOfURL:_copy] isEqual:utf8(draft)]);
    CHECK([[NSData dataWithContentsOfURL:_source] isEqual:utf8(sample)]);
    [view insertText:@"追記" replacementRange:NSMakeRange(0, 2)];
    _decision = SaveFirst;
    _choice = _empty;
    return Open;
  case 12:
    CHECK(!view.string.length && !view.undoManager.canUndo && !self.window.documentEdited);
    CHECK([self.document isEqual:_empty]);
    _choice = _copy;
    return Open;
  case 13:
    CHECK([view.string isEqual:@"追記\r\n大阪と𠮷野\n京都"]);
    CHECK([utf8(@"外部更新") writeToURL:_copy atomically:YES]);
    [view insertText:@"!" replacementRange:NSMakeRange(0, 0)];
    return Save;
  case 14:
    CHECK([self.status.stringValue hasPrefix:@"元のファイル"]);
    CHECK([view.string hasPrefix:@"!追記"] && self.window.documentEdited);
    CHECK([[NSData dataWithContentsOfURL:_copy] isEqual:utf8(@"外部更新")]);
    _choice = _backup;
    return SaveAs;
  case 15:
    CHECK([self.document isEqual:_backup] && !self.window.documentEdited);
    CHECK([[NSData dataWithContentsOfURL:_backup] isEqual:utf8(@"!追記\r\n大阪と𠮷野\n京都")]);
    _choice = [self fixture:@"bom.txt" bytes:utf8(@"\ufeff地図\n")];
    return Open;
  case 16:
    CHECK([view.string isEqual:@"地図\n"]);
    [view insertText:@"駅" replacementRange:NSMakeRange(0, 0)];
    _decision = SaveFirst;
    _choice = _empty;
    return Open;
  case 17:
    CHECK(!view.string.length && [self.document isEqual:_empty]);
    CHECK([[NSData dataWithContentsOfURL:[_folder URLByAppendingPathComponent:@"bom.txt"]]
        isEqual:utf8(@"\ufeff駅地図\n")]);
    [view insertText:@"終了時の保存" replacementRange:NSMakeRange(0, 0)];
    _decision = SaveFirst;
    return Close;
  default:
    CHECK(NO);
    return Close;
  }
}

- (void)waitForCommand {
  @try {
    Command command = [self step];
    if (command == SaveAs) {
      [self shortcut:@"S" code:1];
    } else if (command == Close && _step == 10) {
      CHECK([self applicationShouldTerminate:NSApp] == NSTerminateCancel);
    } else if (command == Close && _step == 18) {
      [self shortcut:@"q" code:12];
    } else if (command == Close) {
      CHECK(![self windowShouldClose:self.window]);
    } else {
      NSMenuItem *item = [NSApp.mainMenu itemAtIndex:1].submenu.itemArray[command - 1];
      CHECK(item.tag == command && item.target == self);
      CHECK([NSApp sendAction:item.action to:item.target from:item]);
    }
    CHECK(self.pending == command);
  } @catch (NSException *exception) {
    fprintf(stderr, "desktop-files exception at step %u (%s)\n", _step, exception.name.UTF8String);
    exit(EXIT_FAILURE);
  }
}

- (void)shutdown {
  CHECK(_step == 18 && !self.window.documentEdited);
  CHECK([[NSData dataWithContentsOfURL:self.document] isEqual:utf8(@"終了時の保存")]);
  [self checkCleanup];
  [super shutdown];
  CHECK(!self.editor.delegate && !self.window.delegate && !NSApp.delegate);
  puts("desktop-files OK: 18 steps, shortcuts, marked text, clipboard, undo, cancellation, UTF-8, failed "
       "write, retry, close");
}
@end

// A second process covers the other exit path, including the event loop.
@interface NXDiscard : NXNote
@end

@implementation NXDiscard {
  NSURL *_file;
  unsigned _turn;
}

- (NSURL *)choose:(Command)command {
  CHECK(command == Save && !_file);
  _file = [NSURL fileURLWithPath:[NSUUID.UUID.UUIDString stringByAppendingString:@".txt"]].absoluteURL;
  CHECK(![NSFileManager.defaultManager fileExistsAtPath:_file.path]);
  return _file;
}

- (Decision)confirm {
  CHECK(_turn == 2 && self.window.documentEdited);
  return Discard;
}

- (void)waitForCommand {
  if (++_turn == 1) {
    [self.window.contentView layoutSubtreeIfNeeded];
    CHECK(self.editor.enclosingScrollView.contentSize.height > 200);
    CHECK(self.editor.enclosingScrollView.contentSize.width > 400);
    CHECK(!self.window.visible && self.window.firstResponder == self.editor);
    [self.editor insertText:@"一行目" replacementRange:NSMakeRange(0, 0)];
    NSStackView *bar = (NSStackView *)self.window.contentView.subviews.firstObject;
    CHECK([bar isKindOfClass:NSStackView.class]);
    NSButton *save = (NSButton *)bar.arrangedSubviews[1];
    CHECK([save sendAction:save.action to:save.target] && self.pending == Save);
  } else {
    CHECK(_turn == 2 && [self.document isEqual:_file] && !self.window.documentEdited);
    [self.editor insertText:@"二行目" replacementRange:NSMakeRange(0, 0)];
    dispatch_async(dispatch_get_main_queue(), ^{
      CHECK([self applicationShouldTerminate:NSApp] == NSTerminateCancel);
    });
    [super waitForCommand];
    CHECK(self.pending == Close);
  }
}

- (void)shutdown {
  CHECK(_turn == 2);
  CHECK([[NSData dataWithContentsOfURL:_file] isEqual:utf8(@"一行目")]);
  [super shutdown];
  puts("desktop-files OK: new document, save button, quit request, discard");
}
@end

NXNote *makeTrial(void) {
  if (getenv("NX_NOTE_DISCARD"))
    return [NXDiscard new];
  return [NXExercise new];
}
