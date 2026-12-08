// Draws emoji with Apple Color Emoji (CoreText handles skin tones, ZWJ families, flags, keycaps).
// usage: emoji <out_dir> <px>   stdin: one "<name>\t<emoji>" per line -> <out_dir>/<name>.png (px tall, cropped wide)
import CoreGraphics
import CoreText
import Foundation
import ImageIO
import UniformTypeIdentifiers

let args = CommandLine.arguments
let outDir = args[1]
let px = CGFloat(Double(args[2]) ?? 160)
let font = CTFontCreateWithName("AppleColorEmoji" as CFString, px, nil)

while let line = readLine() {
    let parts = line.split(separator: "\t", maxSplits: 1).map(String.init)
    if parts.count < 2 { continue }
    let s = NSAttributedString(string: parts[1], attributes: [kCTFontAttributeName as NSAttributedString.Key: font])
    let ctl = CTLineCreateWithAttributedString(s)
    let w = Int(ceil(CTLineGetTypographicBounds(ctl, nil, nil, nil))) + 4
    let h = Int(ceil(px * 1.6))
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpace(name: CGColorSpace.sRGB)!,
                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { continue }
    ctx.textPosition = CGPoint(x: 2, y: CTFontGetDescent(font) + px * 0.25)
    CTLineDraw(ctl, ctx)
    guard let img = ctx.makeImage() else { continue }
    let url = URL(fileURLWithPath: outDir).appendingPathComponent(parts[0] + ".png")
    if let dst = CGImageDestinationCreateWithURL(url as CFURL, UTType.png.identifier as CFString, 1, nil) {
        CGImageDestinationAddImage(dst, img, nil)
        CGImageDestinationFinalize(dst)
    }
}
