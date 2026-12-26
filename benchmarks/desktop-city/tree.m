// Exercise the tree independently of the AppKit adapter and graphics.
#import "naxus_ui_renderer.h"
#import "naxus_ui_edit.h"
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

static void editStates(void) {
  NXEditBuffer *input = [NXEditBuffer new];
  NSRange implicit = NSMakeRange(NSNotFound, 0), zero = NSMakeRange(0, 0);
  NSString *text = nxSingleLine(@"京\r\ne\u0301");
  CHECK([text isEqual:@"京e\u0301"]);
  CHECK([input replace:implicit with:text mark:NO selection:zero]);
  CHECK([input step:NO] == 1);
  [input move:1 extend:YES];
  CHECK(NSEqualRanges(input.selection, NSMakeRange(1, 2)));
  CHECK(![input replace:implicit with:@"あ" mark:YES selection:NSMakeRange(9, 2)]);
  CHECK(input.cursor == 2 && ![input restore:NO]);
  CHECK([input replace:implicit with:@"" mark:YES selection:zero]);
  CHECK([input.text isEqual:@"京"] && [input restore:NO]);
  CHECK([input.text isEqual:text] && input.cursor == 1 && input.anchor == 3);
  CHECK([input restore:YES] && [input.text isEqual:@"京"]);
  [input reset:@"大阪"];
  CHECK(![input restore:NO] && ![input restore:YES] && !input.marked.length);
  puts("PASS single-line edit states");
}

static void inputStates(void) {
  NXElement *node = [NXElement new];
  node.layout = (NXLayout){.frame = {2, 3, 30, 40}, .visible = {4, 5, 10, 15}};
  CHECK(buttonContains(node, 4, 5) && buttonContains(node, 13.99, 19.99));
  CHECK(!buttonContains(node, 3, 5) && !buttonContains(node, 4, 4));
  CHECK(!buttonContains(node, 14, 5) && !buttonContains(node, 4, 20));
  NXButtonState *state = [NXButtonState new];
  CHECK(![state pointer:NXDown inside:NO] && ![state pointer:NXUp inside:YES]);
  CHECK(![state pointer:NXDown inside:YES] && state.pressed);
  CHECK(![state pointer:NXCancel inside:YES] && ![state pointer:NXUp inside:YES]);
  state.focused = YES;
  CHECK(![state activation:NXSpace down:YES repeat:NO composing:NO] && state.pressed);
  CHECK(![state activation:NXSpace down:NO repeat:NO composing:YES] && !state.pressed);
  CHECK(![state activation:NXReturn down:YES repeat:NO composing:YES] && !state.pressed);
  CHECK(![state activation:NXReturn down:NO repeat:NO composing:NO]);
  puts("PASS input states and clipped edges");
}

int main(void) {
  @autoreleasepool {
    inputStates();
    editStates();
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
      NSArray<NXPaint *> *list = displayList(s.root, 3, ^NXButtonState *(NXElement *node) {
        (void)node;
        CHECK(0);
        return nil;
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
