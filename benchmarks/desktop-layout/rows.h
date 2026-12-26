#import "surface.h"

@interface RowsView : NSView
@property NSInteger count, selected;
@property(copy) NSString *prefix;
@property(readonly) NSInteger first, end, built, generated;
@property(readonly) NSArray<NSNumber *> *updates;
- (void)refresh;
- (void)disconnect;
@end
