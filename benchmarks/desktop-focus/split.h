// Probe AppKit responders on this test window only. The OS preference can
// skip buttons, so verify the full template ring separately from text entry.
static void focusRing(NXScreen *s, NSArray<NSControl *> *order) {
  CHECK(order.count == 4 && [s.focusOrder isEqual:order]);
  CHECK(s.window.initialFirstResponder == order[0]);
  for (NSUInteger i = 0; i < order.count; i++) {
    NSControl *c = order[i];
    CHECK(c.nextKeyView == order[(i + 1) % order.count]);
    CHECK(c.previousKeyView == order[(i + order.count - 1) % order.count]);
  }
}

static id<NSTextInputClient> focusField(NXScreen *s, NSControl *field) {
  CHECK([s.window makeFirstResponder:field]);
  id editor = [field isKindOfClass:NXLineInput.class] ? (id)field : field.currentEditor;
  CHECK(editor && s.window.firstResponder == editor);
  return editor;
}

static void editField(NXScreen *s, NSControl *field, NSString *value) {
  id<NSTextInputClient> editor = focusField(s, field);
  [editor insertText:value replacementRange:NSMakeRange(0, field.stringValue.length)];
  [s flush];
  CHECK(!s.failed && [field.stringValue isEqual:value]);
  CHECK(s.window.firstResponder == (id)editor);
}

static void filterFiles(NXScreen *s, NSArray<NSControl *> *order, NXPart *row) {
  editField(s, order[0], @"日本語");
  CHECK(s.parts[row.key] == row && row.parent.children.count == 1);
  CHECK([row.text hasSuffix:@".txt"]);
  geometry(s);
  editField(s, order[0], @"なし");
  for (NXPart *part in s.parts.allValues)
    CHECK(part.kind != 6);
  CHECK(!row.control.superview);
  [order[1] performClick:nil];
  [s flush];
  CHECK(!s.failed && !order[0].stringValue.length);
  int rows = 0;
  for (NXPart *part in s.parts.allValues)
    rows += part.kind == 6;
  CHECK(rows == 2);
  CHECK([order[2].stringValue isEqual:@"左だけ編集"]);
  CHECK([order[3].stringValue isEqual:@"右だけ編集"]);
  focusRing(s, order);
  geometry(s);
}
