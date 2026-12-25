// Same host and input sequence without Naxus or its runtime.
#include "host.m"

int probe_event(void) {
  if (kind == Resolve)
    return [scenario isEqual:@"defer-deny"] ? Deny : Accept;
  if (kind == Quit && [scenario hasPrefix:@"defer"])
    return Defer;
  if (kind == Close || kind == Quit)
    return [scenario isEqual:@"deny"] ? Deny : Accept;
  return 0;
}

int main(void) { return probe_run(); }
