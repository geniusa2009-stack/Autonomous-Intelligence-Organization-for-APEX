// Rasterise every page of a PDF with Apple PDFKit (the engine behind Preview) into 8-bit BMPs of a fixed pixel size.
// Run by `osascript -l JavaScript`: no GUI, no compiler, no Python bridge. Arguments: pdf, output prefix, px per pt.
ObjC.import('PDFKit');
ObjC.import('AppKit');
function run(a) {
  const doc = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));
  if (doc.isNil()) throw new Error('PDFKit could not open the PDF');
  const scale = Number(a[2]), n = Number(doc.pageCount);
  for (let i = 0; i < n; i++) {
    const page = doc.pageAtIndex(i), box = page.boundsForBox(0);          // 0 = media box
    const w = Math.round(box.size.width * scale), h = Math.round(box.size.height * scale);
    const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, w, h, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
    const ctx = $.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep);
    $.NSGraphicsContext.saveGraphicsState;
    $.NSGraphicsContext.setCurrentContext(ctx);
    $.NSColor.whiteColor.setFill;
    $.NSRectFill($.NSMakeRect(0, 0, w, h));
    const t = $.NSAffineTransform.transform;
    t.scaleBy(scale);
    t.concat;
    page.drawWithBoxToContext(0, ctx.CGContext);
    ctx.flushGraphics;
    $.NSGraphicsContext.restoreGraphicsState;
    const ok = rep.representationUsingTypeProperties(1, $({})).writeToFileAtomically(a[1] + String(i + 1) + '.bmp', true);
    if (!ok) throw new Error('page image not written');
  }
  const v = $.NSBundle.bundleWithIdentifier('com.apple.PDFKit').objectForInfoDictionaryKey('CFBundleVersion');
  return JSON.stringify({pages: n, version: String(ObjC.unwrap(v))});
}
