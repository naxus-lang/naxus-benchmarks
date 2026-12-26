#import "package.h"
#include <stdio.h>
#include <sys/stat.h>

static NSString *revision(void) { return [NSString stringWithFormat:@"%d", NX_MEMO_REVISION]; }

NSString *memoHeading(void) { return [NSString stringWithFormat:@"試験文書  ·  第 %@ 版", revision()]; }

NSURL *memoDocuments(void) {
  NSURL *parent = NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent;
  return [parent URLByAppendingPathComponent:@"Naxus Memo Documents" isDirectory:YES];
}

static BOOL existingFolder(NSURL *url) {
  struct stat st;
  return lstat(url.fileSystemRepresentation, &st) == 0 && S_ISDIR(st.st_mode);
}

// Install samples once, without ever merging files into an existing directory.
// Only a complete copy becomes visible, even on simultaneous first launches.
static BOOL prepareDocuments(void) {
  NSBundle *bundle = NSBundle.mainBundle;
  if (![[bundle objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:revision()])
    return NO;
  NSURL *source = [bundle.resourceURL URLByAppendingPathComponent:@"Samples" isDirectory:YES];
  NSURL *dest = memoDocuments();
  if (!existingFolder(source))
    return NO;
  struct stat st;
  if (!lstat(dest.fileSystemRepresentation, &st))
    return S_ISDIR(st.st_mode);
  if (errno != ENOENT)
    return NO;
  NSURL *stage = [dest.URLByDeletingLastPathComponent
      URLByAppendingPathComponent:[@".memo-" stringByAppendingString:NSUUID.UUID.UUIDString]
                      isDirectory:YES];
  NSFileManager *fm = NSFileManager.defaultManager;
  if (![fm copyItemAtURL:source toURL:stage error:NULL])
    return NO;
  if (!renamex_np(stage.fileSystemRepresentation, dest.fileSystemRepresentation, RENAME_EXCL))
    return YES;
  [fm removeItemAtURL:stage error:NULL];
  return existingFolder(dest);
}

@interface NXPackagedNote : NXDockNote
@property BOOL checking;
@end

@implementation NXPackagedNote
- (void)waitForCommand {
  if (!_checking) {
    [super waitForCommand];
    return;
  }
  // Local installation check. Use the normal editor and background directory
  // reader without focusing a window or opening any document.
  NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:10];
  while (!self.received && deadline.timeIntervalSinceNow > 0)
    [NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode
                        beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
  if (!self.received || self.editor.window != self.window || self.window.visible ||
      ![self.folder.path isEqual:memoDocuments().path]) {
    fputs("Memo startup failed\n", stderr);
    exit(EXIT_FAILURE);
  }
  printf("Naxus Memo build %d ready\n", NX_MEMO_REVISION);
  [self enqueue:Close];
}
@end

NXNote *makePackagedNote(void) {
  BOOL check = [NSProcessInfo.processInfo.arguments containsObject:@"--check"];
  if (!prepareDocuments()) {
    if (!check) {
      [NSApplication sharedApplication];
      NSAlert *alert = [NSAlert new];
      alert.messageText = @"試験文書を準備できません";
      alert.informativeText = @"アプリを専用の書き込み可能なフォルダに展開してください。";
      [alert runModal];
    }
    fputs("Memo documents unavailable\n", stderr);
    return nil;
  }
  NXPackagedNote *note = [NXPackagedNote new];
  note.checking = check;
  [note start:!check];
  return note;
}
