@import AppKit;

// The direct C entry owns the event loop. Ask AppKit to quit on its next turn.
void request_quit(void) {
  dispatch_async(dispatch_get_main_queue(), ^{ [NSApp terminate:nil]; });
}
