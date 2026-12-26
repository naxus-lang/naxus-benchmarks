// No AppKit headers. Exercise the direct SDK entry and callback error path.
#include "naxus_platform.h"
#include <assert.h>
#include <string.h>
#include <sched.h>

extern void request_quit(void);
static atomic_bool stopped;
static void complete(void *context, const atomic_bool *cancel) {
  assert(context && !atomic_load(cancel));
  atomic_store(&stopped, true);
}
static NXReply accept(void *context, const NXPlatformEvent *event) {
  int *calls = context;
  switch ((*calls)++) {
  case 0:
    assert(event->kind == NXFocus && event->field == 1);
    return NXContinue;
  case 1:
    assert(atomic_load(&stopped) && event->kind == NXComplete);
    request_quit();
    return NXContinue;
  default:
    assert(event->kind == NXRequestQuit);
    return NXAccept;
  }
}

static void work(void *context, const atomic_bool *cancel) {
  (void)context;
  while (!atomic_load(cancel))
    sched_yield();
  atomic_store(&stopped, true);
}
static NXReply fail(void *context, const NXPlatformEvent *event) {
  int *calls = context;
  assert(event->kind == NXFocus && event->field == 1);
  ++*calls;
  return NXFailed;
}
static NXReply on_event(void *context, const NXPlatformEvent *event) {
  NXWindowState *s = context;
  assert(s->delivering);
  assert(nx_dispatch(s, *event) == NXContinue);
  if (event->kind == NXRequestClose)
    return NXDefer;
  if (event->kind == NXResolve)
    return NXDeny;
  assert(event->kind == NXTextChanged && !strcmp(event->text, "abc"));
  return NXContinue;
}
int main(int argc, char **argv) {
  NXWindowState s = {0};
  s.platform = (NXPlatform){&s, on_event, work, true};
  assert(nx_dispatch(&s, (NXPlatformEvent){.kind = NXRequestClose}) == NXDefer);
  assert(nx_dispatch(&s, (NXPlatformEvent){.kind = NXRequestQuit}) == NXContinue);
  assert(nx_dispatch(&s, (NXPlatformEvent){.kind = NXTextChanged, .text = "abc"}) == NXContinue);
  assert(nx_dispatch(&s, (NXPlatformEvent){.kind = NXResolve}) == NXDeny);
  assert(!s.pending && !s.failed && !s.closing);
  int calls = 0;
  assert(nx_platform_run((NXPlatform){0}) == 1);
  if (argc == 2 && !strcmp(argv[1], "complete")) {
    assert(nx_platform_run((NXPlatform){&calls, accept, complete, true}) == 0);
    assert(calls == 3);
    return 0;
  }
  assert(nx_platform_run((NXPlatform){&calls, fail, work, true}) == 1);
  assert(calls == 1 && atomic_load(&stopped));
}
