#import "directory.h"
#import "note.h"
#import "rows.h"

BOOL fileRowPixels(NSRect rect, NSInteger count, int scale, int *start, int *end);

@interface NXFileRows : RowsView
@property(copy) void (^openFile)(NSString *);
@end

@interface NXFolderNote : NXNote
@property(readonly) NXFileRows *rows;
@property(readonly) NSURL *folder;
@property(readonly) NXDirectory *directory;
@property(readonly) NSTextField *summary;
@property(readonly) NSUInteger received;
- (ReadNames)reader;
- (void)update:(NSArray<NSString *> *)names;
@end

// Commands from the sidebar share the existing note controller's IME guard.
@interface NXNote (Commands)
- (void)enqueue:(Command)command;
@end
