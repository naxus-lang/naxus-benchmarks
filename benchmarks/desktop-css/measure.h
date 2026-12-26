static NXPart *element(NXScreen *s, int kind, NSString *text) {
  for (NXPart *p in s.parts.allValues)
    if (p.kind == kind && (!text || [p.text isEqual:text]))
      return p;
  return nil;
}

static void measured(NXScreen *s) {
  NXPart *input = element(s, 4, nil), *hint = element(s, 3, nil);
  NXPart *report = element(s, 5, @"確認");
  NXPart *reverse = element(s, 5, @"並べ替え");
  CHECK(input && hint && report && reverse && report.control.font.pointSize == 16);
  NSTextField *field = (id)input.control;
  CHECK([s.window makeFirstResponder:field]);
  NSTextView *editor = (id)field.currentEditor;
  [editor insertText:@"京" replacementRange:NSMakeRange(NSNotFound, 0)];
  [s flush];
  editor.selectedRange = NSMakeRange(0, 1);
  NXPart *tokyo = element(s, 6, @"東京"), *kyoto = element(s, 6, @"京都");
  NSControl *row = tokyo.control;
  NSArray *bindings = [s.subscriptions copy];
  CHECK(tokyo && kyoto && bindings.count == 4 && actions == 1);
  CGFloat shortWidth = 0, narrow = 0;
  for (int step = 0; step < 6; ++step) {
    CGFloat width = (CGFloat[]){600, 340, 340, 800, 600, 600}[step];
    if (step == 2) {
      [report.control performClick:nil];
      [s flush];
      CHECK([report.text isEqual:@"Check result count"]);
    }
    if (step == 4) {
      [reverse.control performClick:nil];
      [s flush];
    }
    CGFloat height = step == 5 ? kyoto.layout.frame.y + 10 : 560;
    [s.window setContentSize:NSMakeSize(width, height)];
    if (step == 3)
      [s.window setFrameOrigin:NSMakePoint(80, 120)];
    [s.window displayIfNeeded];
    geometry(s);
    CHECK(input.control == field && element(s, 4, nil) == input);
    CHECK(field.currentEditor == editor && editor == s.window.firstResponder);
    CHECK([editor.string isEqual:@"京"] && NSEqualRanges(editor.selectedRange, NSMakeRange(0, 1)));
    CHECK([s.subscriptions isEqual:bindings] && !s.pending.count && actions == 1);
    CHECK(tokyo == element(s, 6, @"東京") && kyoto == element(s, 6, @"京都"));
    CHECK(tokyo.control == row && (tokyo.layout.frame.y < kyoto.layout.frame.y) == (step < 4));
    CHECK((tokyo.parent.children.firstObject == tokyo) == (step < 4));
    CHECK(NSWidth(report.control.frame) == report.control.fittingSize.width);
    CHECK(NSWidth(field.frame) == width - 40 - NSWidth(report.control.frame));
    CHECK(NSHeight(field.frame) >= field.fittingSize.height);
    CHECK(NSHeight(report.control.frame) >= report.control.fittingSize.height);
    CHECK([((NSButton *)report.control).attributedTitle attribute:NSForegroundColorAttributeName
        atIndex:0 effectiveRange:NULL]);
    if (step == 1)
      shortWidth = NSWidth(report.control.frame);
    if (step == 2) {
      CHECK(NSWidth(report.control.frame) > shortWidth);
      narrow = NSHeight(hint.control.frame);
    }
    if (step == 3)
      CHECK(NSHeight(hint.control.frame) < narrow);
    if (step == 5)
      CHECK(kyoto.layout.visible.height == 10 && !tokyo.layout.visible.height);
    printf("step=%d width=%g label=%g input=%g button=%g rows=%g,%g scale=%g\n",
           step, width, NSHeight(hint.control.frame), NSWidth(field.frame),
           NSWidth(report.control.frame), tokyo.layout.visible.height,
           kyoto.layout.visible.height, s.window.backingScaleFactor);
  }
  [s.window performClose:nil];
  CHECK(!s.parts.count && !s.subscriptions.count && !s.elements.count && !field.currentEditor);
  puts("PASS measured text, controls, layout, hit tests and accessibility");
}
