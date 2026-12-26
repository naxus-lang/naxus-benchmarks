// Standalone, unsaved document. The host supplies only a window and menus.
#import "naxus_desktop_multiline.h"
#import "naxus_macos_loop.h"

@interface Demo : NSObject <NSWindowDelegate>
@property(strong) NXMultilineInput *editor;
@end
@implementation Demo
- (void)windowWillClose:(NSNotification *)note {
  nx_mac_stop();
}
@end

int main(int argc, const char **argv) {
  @autoreleasepool {
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    NSMenu *bar = [NSMenu new];
    NSMenu *app = [NSMenu new];
    [bar addItemWithTitle:@"" action:NULL keyEquivalent:@""].submenu = app;
    [app addItemWithTitle:@"閉じる"
                   action:@selector(performClose:)
            keyEquivalent:@"w"];
    [app addItemWithTitle:@"終了"
                   action:@selector(performClose:)
            keyEquivalent:@"q"];
    NSMenu *edit = [[NSMenu alloc] initWithTitle:@"編集"];
    [bar addItemWithTitle:edit.title action:NULL keyEquivalent:@""].submenu =
        edit;
    [edit addItemWithTitle:@"元に戻す"
                    action:@selector(undo:)
             keyEquivalent:@"z"];
    [edit addItemWithTitle:@"やり直す"
                    action:@selector(redo:)
             keyEquivalent:@"Z"]
        .keyEquivalentModifierMask =
        NSEventModifierFlagCommand | NSEventModifierFlagShift;
    [edit addItem:NSMenuItem.separatorItem];
    [edit addItemWithTitle:@"切り取り"
                    action:@selector(cut:)
             keyEquivalent:@"x"];
    [edit addItemWithTitle:@"コピー"
                    action:@selector(copy:)
             keyEquivalent:@"c"];
    [edit addItemWithTitle:@"貼り付け"
                    action:@selector(paste:)
             keyEquivalent:@"v"];
    [edit addItemWithTitle:@"すべて選択"
                    action:@selector(selectAll:)
             keyEquivalent:@"a"];
    NSApp.mainMenu = bar;
    NSWindow *window =
        [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 540, 320)
                                    styleMask:NSWindowStyleMaskTitled |
                                              NSWindowStyleMaskClosable |
                                              NSWindowStyleMaskResizable
                                      backing:NSBackingStoreBuffered
                                        defer:NO];
    window.releasedWhenClosed = NO;
    window.title = @"Naxus 複数行エディター（保存なし）";
    window.contentMinSize = NSMakeSize(100, 60);
    Demo *host = [Demo new];
    window.delegate = host;
    NXMultilineInput *editor =
        [[NXMultilineInput alloc] initWithFrame:window.contentView.bounds];
    if (!editor)
      return 1;
    host.editor = editor;
    editor.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    [window.contentView addSubview:editor];
    [editor applyModel:@"京都から大阪へ\n\nKyoto Station "
                       @"から電車に乗り、大阪駅で友人と合流しました。\n次の目的"
                       @"地は神戸です。\n"];
    [editor moveLeft:nil];
    [window center];
    [window makeKeyAndOrderFront:nil];
    [window makeFirstResponder:editor];
    [NSApp activate];
    if (argc == 2 && !strcmp(argv[1], "--smoke")) {
      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 300 * NSEC_PER_MSEC),
                     dispatch_get_main_queue(), ^{
        if (window.firstResponder != editor || !editor.row.image.contents)
          exit(1);
        NSTextInputContext *ctx = editor.inputContext;
        printf("window key=%d active=%d current=%d source=%s\n",
               window.keyWindow, NSApp.active,
               ctx == NSTextInputContext.currentInputContext,
               ctx.selectedKeyboardInputSource.UTF8String ?: "unknown");
        [window performClose:nil];
      });
    }
    [NSApp run];
    window.delegate = nil;
    [host.editor disconnectInput];
  }
  return 0;
}
