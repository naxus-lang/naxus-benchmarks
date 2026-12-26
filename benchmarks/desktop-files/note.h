@import AppKit;

// Values shared with main.nx. Only the Naxus loop advances a command.
typedef enum { Open = 1, Save, SaveAs, Close } Command;
typedef enum { Cancel, SaveFirst, Discard } Decision;

#ifdef NX_NOTE_CUSTOM
@protocol NXMemoEditing <NSTextInputClient>
@property(copy) NSString *string;
@property NSRange selectedRange;
@property CGFloat documentOffset;
@property(readonly) BOOL hasHistory;
- (void)disconnectInput;
@end
typedef NSControl<NXMemoEditing> NXNoteEditor;
NXNoteEditor *newMemoEditor(void);
#else
typedef NSTextView NXNoteEditor;
#endif

@interface NXNote : NSObject <NSApplicationDelegate, NSWindowDelegate, NSTextViewDelegate>
@property(readonly) NSWindow *window;
@property(readonly) NXNoteEditor *editor;
@property(readonly) NSURL *document;
@property(readonly) NSTextField *status;
@property(readonly) Command pending;
- (void)start:(BOOL)visible;
- (void)shutdown;
- (void)waitForCommand;
- (void)request:(id)sender;
- (Command)next;
- (Decision)confirm;
- (Decision)guard;
- (NSURL *)choose:(Command)command;
- (BOOL)prepare:(Command)command;
- (const char *)path;
- (const char *)content;
- (void)appendScalar:(int)scalar;
- (void)finish:(Command)command error:(int)error;
@end
