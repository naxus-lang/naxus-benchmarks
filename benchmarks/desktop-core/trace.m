// macOS side of the Native trace. Only the probe sees synthetic callbacks.
#import "naxus_ui_tree.h"
#import "naxus_ui_edit.h"
#include "../desktop-city/check.h"

static int events;
static id first(id scope, id value) {
  if ([value intValue] == 1) {
    puts("1");
    ++events;
    ui_detach(scope, 2);
  }
  return nil;
}
static id removed(id scope, id value) {
  (void)scope;
  CHECK([value intValue] == 0);
  return nil;
}
static id third(id scope, id value) {
  (void)scope;
  if ([value intValue] == 1) {
    puts("3");
    ++events;
  }
  return nil;
}
static id change(id scope, id value) {
  ui_set(scope, 7, value);
  return nil;
}

static void sample(NXEditBuffer *b, int changes) {
  puts(b.text.UTF8String);
  printf("%lld\n%lld\n%lu\n%d\n", b.state.anchor, b.state.cursor,
         (unsigned long)b.past.count, changes);
}

static void snapshots(void) {
  NXEditBuffer *b = [NXEditBuffer new];
  NSRange caret = NSMakeRange(NSNotFound, 0);
  for (NSNumber *length in @[@31, @32, @255, @256, @257]) {
    NSUInteger n = length.unsignedIntegerValue;
    NSString *prefix = [@"" stringByPaddingToLength:n - 4 withString:@"京" startingAtIndex:0];
    [b reset:prefix];
    [b move:prefix.length extend:NO];
    NSString *tail = @"𠮷e\u0301";
    CHECK([b replace:caret with:tail mark:NO selection:NSMakeRange(0, 0)]);
    NSString *expected = [prefix stringByAppendingString:tail];
    NSString *retained = [b.text copy];
    CHECK(retained.length == n && [retained isEqual:expected] && [expected isEqual:retained]);
    CHECK(retained.hash == expected.hash && !strcmp(retained.UTF8String, expected.UTF8String));
    CHECK([[retained substringFromIndex:n - 4] isEqual:tail]);
    CHECK(NSEqualRanges([retained rangeOfComposedCharacterSequenceAtIndex:n - 1],
                        NSMakeRange(n - 2, 2)));
    CHECK([b restore:NO] && [b.text isEqual:prefix] && [retained isEqual:expected]);
    CHECK([b restore:YES] && [b.text isEqual:retained]);
    [b reset:retained];
    CHECK([b.text isEqual:expected] && !b.past.count);
  }
}

static void mounts(void) {
  NXTree *tree = [NXTree new];
  ui_attach(tree, 1);
  __weak NXElement *child;
  @autoreleasepool {
    tree.draft = [NSMutableArray new];
    ui_group(tree, 1, 0, -1, 8);
    ui_element(tree, 1, 1, 0, 4, @"京", nil, 1);
    ui_style(tree, "flex-basis", 75);
    ui_style(tree, "flex", 1);
    ui_style(tree, "flex-shrink", 0);
    CHECK(![tree commitTree]);
    child = tree.elements[@1];
    CHECK([child.style[@"flex-basis"] isEqual:@0] && [child.style[@"flex-shrink"] isEqual:@0]);
    tree.draft = [NSMutableArray new];
    ui_group(tree, 1, 0, -1, 8);
    ui_group(tree, 1, 0, -1, 8);
    CHECK([[tree commitTree] isEqual:@"duplicate desktop key"]);
    tree.draft = [NSMutableArray new];
    ui_group(tree, 1, 1, 99, 8);
    CHECK([[tree commitTree] isEqual:@"missing desktop parent"]);
    CHECK(tree.elements[@1] == child && child.parent == tree.elements[@0]);
    tree.draft = [NSMutableArray new];
    ui_group(tree, 1, 0, -1, 9);
    ui_element(tree, 1, 1, 0, 4, @"京", nil, 1);
    CHECK(![tree commitTree] && tree.elements[@1] != child);
    tree.draft = nil;
  }
  CHECK(!child);
  ui_detach(tree, 1);
  CHECK(!tree.elements.count && !tree.root.children.count);
  [tree clearTree];
  [tree clearTree];
}

int main(void) {
  __weak NXScope *closed;
  __weak NXEditBuffer *released;
  @autoreleasepool {
    mounts();
    snapshots();
    NXScope *s = [NXScope new];
    closed = s;
    ui_set(s, 7, @0);
    for (int i = 1; i <= 3; ++i)
      ui_attach(s, i);
    ui_subscribe(s, 1, 7, first);
    ui_subscribe(s, 2, 7, removed);
    ui_subscribe(s, 3, 7, third);
    ui_action(s, change, @1);
    CHECK(events == 2);
    ui_detach(s, 1);
    ui_detach(s, 3);
    [s clearBindings];
    int before = events;
    ui_action(s, change, @0);
    ui_action(s, change, @1);
    CHECK(events == 2 && !s.subscriptions.count && !s.pending.count);
    printf("%d\n", events - before);

    NXEditBuffer *b = [NXEditBuffer new];
    released = b;
    [b reset:nxSingleLine(@"京𠮷e\u0301都")];
    NSUInteger units[] = {0, 1, 3, 4, 5, 6};
    for (int i = 0; i < 6; ++i) {
      [b move:units[i] extend:NO];
      CHECK(b.cursor == units[i] && b.state.cursor == i);
    }
    [b move:2 extend:NO];
    CHECK(b.cursor == 1);
    [b move:5 extend:NO];
    CHECK([b step:NO] == 3);
    CHECK(NSEqualRanges([b deletion:NO], NSMakeRange(3, 2)));
    [b move:[b step:NO] extend:YES];
    [b arrow:YES];
    CHECK(!b.selection.length && b.cursor == 5);
    [b move:[b step:NO] extend:YES];
    CHECK([b step:NO] == 1);
    [b move:[b step:NO] extend:YES];
    CHECK(NSEqualRanges(b.selection, NSMakeRange(1, 4)));
    CHECK(NSEqualRanges([b deletion:YES], b.selection));
    b.scroll = 3.5;
    NSRange r = NSMakeRange(NSNotFound, 0);
    int count = 0;
    sample(b, count);
    count += [b replace:r with:@"に" mark:YES selection:NSMakeRange(1, 0)];
    b.scroll = 0;
    count += [b replace:r with:@"にほん" mark:YES selection:NSMakeRange(1, 2)];
    sample(b, count);
    [b cancel];
    CHECK(b.anchor == 5 && b.cursor == 1 && b.scroll == 3.5 && !b.past.count);
    sample(b, count);
    count += [b replace:r with:@"にほん" mark:YES selection:NSMakeRange(0, 3)];
    count += [b replace:r with:@"日本" mark:NO selection:NSMakeRange(0, 0)];
    CHECK(count == 1 && b.past.count == 1);
    sample(b, count);
    b.scroll = 1;
    count += [b restore:NO];
    sample(b, count);
    count += [b restore:YES];
    CHECK(count == 3 && b.scroll == 1 && [b.text isEqual:@"京日本都"]);
    sample(b, count);
    NSString *retained = b.text;
    [b move:1 extend:NO];
    CHECK([b replace:r with:@"𠮷e\u0301" mark:NO selection:NSMakeRange(0, 0)]);
    CHECK(b.displayLength == 8 && b.cursor == 5 && b.state.cursor == 4);
    CHECK([retained isEqual:@"京日本都"] && [[b substring:NSMakeRange(1, 2)] isEqual:@"𠮷"]);
    CHECK([b replace:NSMakeRange(2, 1) with:@"駅" mark:NO selection:NSMakeRange(0, 0)]);
    CHECK([b.text isEqual:@"京駅e\u0301日本都"]);
    CHECK([b restore:NO] && b.cursor == 5 && [b restore:NO] && [b.text isEqual:retained]);
    CHECK([b restore:YES] && [b restore:YES]);
    CHECK([b.text isEqual:@"京駅e\u0301日本都"]);
    [b reset:@"あ"];
    CHECK(![b replace:r with:@"い" mark:YES selection:NSMakeRange(0, 1)]);
    CHECK(![b replace:r with:@"あ" mark:NO selection:NSMakeRange(0, 0)]);
    CHECK(!b.past.count && !b.marked.length && [b.text isEqual:@"あ"]);
  }
  CHECK(!released && !closed);
}
