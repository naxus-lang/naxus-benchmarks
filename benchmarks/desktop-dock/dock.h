#import "folder.h"

@interface NXEditorPane : NSView
@property(weak) NSScrollView *scroll;
- (void)restoreOrigin;
@end

@interface NXDockNote : NXFolderNote
@property(readonly) NSWindow *floating;
@property(readonly) NSView *pane;
@property(readonly) NSButton *primary, *secondary;
@property(readonly) BOOL editorOnLeft;
@end
