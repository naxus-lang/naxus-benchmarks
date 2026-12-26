// Exercise the tree independently of the AppKit adapter and graphics.
#import "naxus_ui_renderer.h"
#include "check.h"

static void update(NXTree *s, NSArray *rows) {
  s.draft = [NSMutableArray new];
  ui_group(s, 1, 2, -1, 10);
  for (int loop = 3; loop <= 4; ++loop) {
    ui_group(s, 1, loop, 2, 11);
    ui_rows(s, 1, loop, rows, 0, 1);
  }
  CHECK(![s commitTree]);
  s.draft = nil;
}

int main(void) {
  @autoreleasepool {
    NXTree *s = [NXTree new];
    ui_attach(s, 1);
    __weak NXElement *removed;
    @autoreleasepool {
      update(s, @[ @[ @1, @"A" ], @[ @2, @"B" ] ]);
      NXElement *left = s.elements[@3], *right = s.elements[@4];
      NXElement *a = left.children.firstObject;
      removed = left.children.lastObject;
      layoutTree(s, (NXLayoutSize){160, 30}, ^NXLayoutSize(NXElement *e, double width) {
        (void)e;
        (void)width;
        return (NXLayoutSize){80, 22};
      });
      NSArray<NXPaint *> *list = displayList(s.root, 3, ^BOOL(NXElement *node) {
        (void)node;
        CHECK(0);
        return NO;
      });
      CHECK(list.count == 2 && list[0].op == NXFill && list[1].op == NXText);
      CHECK([list[1].text isEqual:@"A"] && list[1].clip.height == 12);
      CHECK(a != right.children.firstObject && a.parent == left);
      update(s, @[ @[ @1, @"C" ] ]);
      CHECK(left.children.firstObject == a && [a.text isEqual:@"C"]);
      CHECK([list[1].text isEqual:@"A"]);
      CHECK(!removed.parent && left.children.count == 1);
    }
    CHECK(!removed);
    __weak NXElement *list = s.elements[@2];
    @autoreleasepool {
      ui_detach(s, 1);
      CHECK(!s.root.children.count && !s.elements.count);
    }
    CHECK(!list);
  }
  puts("PASS independent loops, value update and release");
}
