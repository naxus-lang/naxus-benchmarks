// Link the same generated entry as the AppKit probe, with no window server.
// Only the input font measurements are synthetic.
#import "naxus_ui_renderer.h"
#include "../desktop-city/check.h"
#include <string.h>

// Observe DesktopHost.open() at the window boundary without linking AppKit.
static _Bool configured;
void ui_window(const char *packageName, const NaxusString *title, _Bool named,
               int32_t width, int32_t height, int32_t minWidth, int32_t minHeight,
               int32_t maxWidth, int32_t maxHeight, _Bool resizable, _Bool fullscreen) {
  (void)title;
  CHECK(!configured && !named && !strcmp(packageName, "split"));
  CHECK(width == 460 && height == 460 && resizable && !fullscreen);
  CHECK(!minWidth && !minHeight && !maxWidth && !maxHeight);
  configured = 1;
}

static void render(NXTree *tree, NXEntry entry) {
  [tree.pending removeAllObjects];
  tree.draft = [NSMutableArray new];
  CHECK(!entry(tree, NXRender, nil));
  CHECK(![tree commitTree]);
  tree.draft = nil;
}

static void change(NXTree *tree, NXEntry entry, NXElement *field, NSString *text) {
  CHECK(field.event && !entry(tree, field.event, text));
  CHECK(tree.pending.count == 1 && [tree.pending containsObject:@(field.owner)]);
  render(tree, entry);
  CHECK(tree.elements[field.key] == field);
}

int ui_run(NXEntry entry) {
  @autoreleasepool {
    CHECK(configured);
    NXTree *tree = [NXTree new];
    CHECK(!entry(tree, NXMount, nil));
    render(tree, entry);
    CHECK(tree.root.children.count == 3);
    NXElement *bar = tree.root.children.firstObject, *panes = tree.root.children.lastObject;
    CHECK(bar.kind == 7 && bar.children.count == 3 && panes.kind == 7 && panes.children.count == 2);
    CHECK([panes.style[@"display"] isEqual:@1] && [panes.style[@"flex-direction"] isEqual:@1]);
    NXElement *search = bar.children[1], *clear = bar.children[2];
    NXElement *left = panes.children[0], *right = panes.children[1];
    CHECK(search.kind == 4 && clear.kind == 5 && left.kind == 4 && right.kind == 4);
    CHECK([search.style[@"min-width"] isEqual:@60] && [right.style[@"min-width"] isEqual:@120]);
    CHECK([left.style[@"flex-grow"] isEqual:@1] && [left.style[@"flex-basis"] isEqual:@0]);
    NXMeasure measure = ^NXLayoutSize(NXElement *node, double width) {
      if (node.kind == 6 && node.text.length > 10 && width < 400)
        return (NXLayoutSize){width, 66};
      return (NXLayoutSize){100, 22};
    };
    // The 264 pt minimum includes the gap and both outer insets.
    layoutTree(tree, (NXLayoutSize){265, 400}, measure);
    CHECK(left.layout.frame.width == 120.5 && right.layout.frame.x == 136.5);
    CHECK(left.layout.frame.y == 18 + 48 + 9 + 22 + 9 + 66 + 9 + 8);
    CHECK(buttonContains(clear, 180, 28) && !buttonContains(clear, 176, 28));
    layoutTree(tree, (NXLayoutSize){264, 400}, measure);
    CHECK(right.layout.frame.width == 120 && right.layout.visible.width == 120);
    layoutTree(tree, (NXLayoutSize){224, 400}, measure);
    CHECK(right.layout.visible.width == 88 && left.layout.visible.width == 120);
    layoutTree(tree, (NXLayoutSize){128, 400}, measure);
    CHECK(!right.layout.visible.width && !buttonContains(clear, 140, 32));
    for (NXPaint *p in displayList(tree.root, 4, ^NXButtonState *(NXElement *node) {
      (void)node;
      return nil;
    })) {
      CHECK(p.clip.width > 0 && p.clip.x + p.clip.width <= 128);
      CHECK(![p.text isEqual:@"クリア"]);
    }
    change(tree, entry, left, @"左だけ編集");
    change(tree, entry, right, @"右だけ編集");
    change(tree, entry, search, @"日本語");
    layoutTree(tree, (NXLayoutSize){320, 400}, measure);
    CHECK(left.layout.frame.y == 18 + 48 + 9 + 66 + 9 + 8);
    change(tree, entry, search, @"なし");
    layoutTree(tree, (NXLayoutSize){320, 400}, measure);
    CHECK(left.layout.frame.y == 18 + 48 + 9 + 8);
    change(tree, entry, clear, @"");
    layoutTree(tree, (NXLayoutSize){800, 400}, measure);
    CHECK(!search.text.length && [left.text isEqual:@"左だけ編集"] && [right.text isEqual:@"右だけ編集"]);
    CHECK(left.layout.frame.y == 18 + 48 + 9 + 22 + 9 + 22 + 9 + 8);
    CHECK(!entry(tree, NXDestroy, nil));
    CHECK(!tree.elements.count && !tree.root.children.count && !tree.owners.count);
    puts("PASS split core");
    return 0;
  }
}
