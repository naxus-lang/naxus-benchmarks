// Exercise the tree independently of the AppKit adapter and graphics.
#import "naxus_ui_tree.h"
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
      CHECK(a != right.children.firstObject && a.parent == left);
      update(s, @[ @[ @1, @"C" ] ]);
      CHECK(left.children.firstObject == a && [a.text isEqual:@"C"]);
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
