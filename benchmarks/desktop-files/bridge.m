#import "note.h"

#ifdef NX_NOTE_TEST
NXNote *makeTrial(void);
#endif

void *nx_note_new(void) {
  @autoreleasepool {
#ifdef NX_NOTE_TEST
    NXNote *note = makeTrial();
    [note start:NO];
#else
    NXNote *note = [NXNote new];
    [note start:YES];
#endif
    return (__bridge_retained void *)note;
  }
}

void nx_note_free(void *handle) {
  @autoreleasepool {
    NXNote *note = (__bridge_transfer NXNote *)handle;
    [note shutdown];
  }
}

int nx_note_next(void *handle) {
  @autoreleasepool {
    return [(__bridge NXNote *)handle next];
  }
}

int nx_note_guard(void *handle) {
  @autoreleasepool {
    return [(__bridge NXNote *)handle guard];
  }
}

int nx_note_prepare(void *handle, int command) {
  @autoreleasepool {
    return [(__bridge NXNote *)handle prepare:command];
  }
}

const char *nx_note_path(void *handle) { return [(__bridge NXNote *)handle path]; }
const char *nx_note_content(void *handle) { return [(__bridge NXNote *)handle content]; }

void nx_note_scalar(void *handle, int scalar) { [(__bridge NXNote *)handle appendScalar:scalar]; }

void nx_note_finish(void *handle, int command, int error) {
  @autoreleasepool {
    [(__bridge NXNote *)handle finish:command error:error];
  }
}
