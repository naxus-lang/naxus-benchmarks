// Layout must work with synthetic measurements and no window system.
#import "naxus_ui_layout.h"
#include "../desktop-city/check.h"

static void panel(NXTree *tree, BOOL column) {
  tree.draft = [NSMutableArray new];
  ui_group(tree, 1, 1, -1, 8);
  ui_element(tree, 1, 2, 1, 7, nil, nil, 0);
  ui_style(tree, "display", 1);
  ui_style(tree, "padding", 10);
  ui_style(tree, "gap", 8);
  if (column) {
    ui_style(tree, "flex-direction", 2);
    ui_style(tree, "height", 60);
    ui_style(tree, "overflow-y", 1);
  }
  ui_element(tree, 1, 3, 2, 4, nil, nil, 0);
  if (!column) {
    ui_style(tree, "flex-basis", 75);
    ui_style(tree, "flex", 1);
    ui_style(tree, "min-width", 50);
  }
  ui_style(tree, "flex-shrink", 0);
  ui_element(tree, 1, 4, 2, 2, @"Sample", nil, 0);
  ui_style(tree, "flex-shrink", 0);
  CHECK(![tree commitTree]);
  tree.draft = nil;
}

int main(void) {
  @autoreleasepool {
    NXTree *tree = [NXTree new];
    ui_attach(tree, 1);
    NXMeasure measure = ^NXLayoutSize(NXElement *node, double width) {
      if (node.kind == 7)
        return (NXLayoutSize){width - 12, 0};
      if (node.kind == 4)
        return (NXLayoutSize){100, 29};
      return (NXLayoutSize){71.5, width >= 200 ? 22 : width >= 180 ? 44 : 66};
    };
    panel(tree, NO);
    NXElement *input = tree.elements[@3], *text = tree.elements[@4];
    CHECK([input.style[@"flex-basis"] isEqual:@0]);
    CHECK([input.style[@"flex-shrink"] isEqual:@0]);
    layoutTree(tree, (NXLayoutSize){300, 200}, measure);
    CHECK(input.layout.frame.width == 200.5 && text.layout.frame.x == 218.5);
    CHECK(input.layout.frame.height == 66 && text.layout.frame.height == 66);
    layoutTree(tree, (NXLayoutSize){120, 200}, measure);
    CHECK(input.layout.frame.width == 50 && text.layout.visible.width == 52);
    panel(tree, YES);
    NXElement *container = tree.elements[@2];
    CHECK(input == tree.elements[@3] && text == tree.elements[@4]);
    layoutTree(tree, (NXLayoutSize){240, 200}, measure);
    CHECK(!container.layout.scroller && text.layout.frame.height == 22);
    layoutTree(tree, (NXLayoutSize){210, 200}, measure);
    CHECK(container.layout.scroller && container.layout.documentSize.height == 103);
    CHECK(input.layout.frame.width == 178 && text.layout.frame.height == 66);
    CHECK(text.layout.visible.height == 23);
    projectPanel(container, 43);
    CHECK(!input.layout.visible.height && text.layout.visible.height == 60);
    CHECK(text.layout.frame.y == 22 && text.layout.documentFrame.y == 37);
    ui_detach(tree, 1);
    CHECK(!tree.root.children.count && !tree.elements.count);
    puts("PASS independent layout, cascade, fractional flex, reflow and clipping");
  }
}
