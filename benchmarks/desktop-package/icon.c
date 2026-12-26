// Build the local memo icon at each required resolution without image assets.
#include <CoreGraphics/CoreGraphics.h>
#include <ImageIO/ImageIO.h>
#include <stdlib.h>
#include <string.h>

static void box(CGContextRef context, CGRect rect, CGFloat radius, CGFloat r, CGFloat g, CGFloat b) {
  CGPathRef shape = CGPathCreateWithRoundedRect(rect, radius, radius, NULL);
  CGContextSetRGBFillColor(context, r, g, b, 1);
  CGContextAddPath(context, shape);
  CGContextFillPath(context);
  CGPathRelease(shape);
}

int main(int argc, char **argv) {
  if (argc != 3)
    return 1;
  int n = atoi(argv[1]);
  if (n < 16 || n > 1024)
    return 1;
  CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  CGContextRef c = CGBitmapContextCreate(NULL, n, n, 8, n * 4, space, kCGImageAlphaPremultipliedLast);
  CGColorSpaceRelease(space);
  if (!c)
    return 1;
  CGContextScaleCTM(c, n / 256.0, n / 256.0);
  box(c, CGRectMake(18, 18, 220, 220), 50, 0.06, 0.23, 0.33);
  box(c, CGRectMake(53, 44, 150, 164), 16, 0.21, 0.67, 0.71);
  box(c, CGRectMake(53, 51, 150, 162), 16, 0.99, 0.97, 0.91);
  box(c, CGRectMake(78, 51, 6, 162), 1, 0.75, 0.83, 0.82);
  box(c, CGRectMake(153, 174, 25, 39), 2, 0.92, 0.42, 0.22);
  box(c, CGRectMake(103, 141, 69, 10), 5, 0.06, 0.23, 0.33);
  box(c, CGRectMake(103, 114, 69, 10), 5, 0.06, 0.23, 0.33);
  box(c, CGRectMake(103, 87, 46, 10), 5, 0.06, 0.23, 0.33);
  CGImageRef image = CGBitmapContextCreateImage(c);
  CFURLRef url =
      CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)argv[2], strlen(argv[2]), false);
  CGImageDestinationRef dst = CGImageDestinationCreateWithURL(url, CFSTR("public.png"), 1, NULL);
  if (!image || !dst)
    return 1;
  CGImageDestinationAddImage(dst, image, NULL);
  int ok = CGImageDestinationFinalize(dst);
  CFRelease(dst);
  CFRelease(url);
  CGImageRelease(image);
  CGContextRelease(c);
  return ok ? 0 : 1;
}
