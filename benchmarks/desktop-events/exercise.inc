// Automated tests dispatch local key events. Never send input to another
// process.
- (void)key:(NSString *)text code:(unsigned short)code {
  for (NSNumber *type in @[ @(NSEventTypeKeyDown), @(NSEventTypeKeyUp) ])
    [self.window
        sendEvent:[NSEvent keyEventWithType:type.unsignedIntegerValue
                                         location:NSZeroPoint
                                    modifierFlags:0
                                        timestamp:NSProcessInfo.processInfo
                                                      .systemUptime
                                     windowNumber:self.window.windowNumber
                                          context:nil
                                       characters:text
                      charactersIgnoringModifiers:text
                                        isARepeat:NO
                                          keyCode:code]];
}
- (void)exercise {
  dispatch_after(
      dispatch_time(DISPATCH_TIME_NOW, 80 * NSEC_PER_MSEC),
      dispatch_get_main_queue(), ^{
        if (self.closing || self.finished)
          return;
        [self.window setContentSize:NSMakeSize(530, 200)];
#ifdef NX_TEST_SCALE
        double scale = self.window.backingScaleFactor;
        double other = scale == 1 ? 2 : 1;
        [self scaleChanged:other];
        [self scaleChanged:other];
        [self windowDidChangeBackingProperties:
            [NSNotification notificationWithName:NSWindowDidChangeBackingPropertiesNotification
                                          object:self.window]];
#endif
        [self key:@"a" code:0];
        [self key:@"\t" code:48];
        [self key:@"b" code:11];
        dispatch_after(
            dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC),
            dispatch_get_main_queue(), ^{
              if (self.closing || self.finished)
                return;
              printf("edited=%d focus=%d resized=%d progress=%lu\n",
                     [self.first.stringValue isEqual:@"a"] &&
                         [self.second.stringValue isEqual:@"b"],
                     self.second.currentEditor == self.window.firstResponder,
                     self.window.contentView.bounds.size.width == 530,
                     atomic_load(&progress));
              if ([self.scenario isEqual:@"normal"])
                return;
              if ([self.scenario isEqual:@"deny"]) {
                [self.window performClose:nil];
                [self key:@"c" code:8];
                return;
              }
              if ([self.scenario hasPrefix:@"defer"]) {
                [NSApp terminate:nil];
                [self.window performClose:nil];
                [self key:@"c" code:8];
                return;
              }
              if ([self.scenario isEqual:@"quit"])
                [NSApp terminate:nil];
              else
                [self.window performClose:nil];
            });
      });
}
