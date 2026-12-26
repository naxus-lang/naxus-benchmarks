// A failed expectation is a test result. Keep system crash reporting for
// unexpected faults in the process, including faults in the linked runtime.
#include <stdio.h>
#include <stdlib.h>
#define CHECK(expr)                                                            \
  do {                                                                         \
    if (!(expr)) {                                                             \
      fprintf(stderr, "%s:%d: check failed: %s\n", __FILE__, __LINE__, #expr); \
      exit(EXIT_FAILURE);                                                      \
    }                                                                          \
  } while (0)
