// segment <out_dir> <image>...  ->  for each image, <out_dir>/<same name>.png: an 8-bit person matte at the image's
// own size (white = person). Apple Vision person segmentation (accurate), for footage shot without a green screen.
// Compiled by the editor on first use.
import Foundation
import Vision
import AppKit
import CoreImage

let args = Array(CommandLine.arguments.dropFirst())
guard args.count >= 2 else { FileHandle.standardError.write("usage: segment <out_dir> <image>...\n".data(using: .utf8)!); exit(2) }
let outDir = URL(fileURLWithPath: args[0])
let ctx = CIContext(options: [.workingColorSpace: NSNull()])
let gray = CGColorSpaceCreateDeviceGray()
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate
req.outputPixelFormat = kCVPixelFormatType_OneComponent8

for path in args.dropFirst() {
    autoreleasepool {
        guard let img = NSImage(contentsOfFile: path),
              let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("\(path) none"); return }
        do { try VNImageRequestHandler(cgImage: cg, options: [:]).perform([req]) } catch { print("\(path) none"); return }
        guard let buf = req.results?.first?.pixelBuffer else { print("\(path) none"); return }
        var m = CIImage(cvPixelBuffer: buf)
        m = m.transformed(by: CGAffineTransform(scaleX: CGFloat(cg.width) / m.extent.width,
                                                y: CGFloat(cg.height) / m.extent.height))
        let rect = CGRect(x: 0, y: 0, width: cg.width, height: cg.height)
        let out = outDir.appendingPathComponent(URL(fileURLWithPath: path).deletingPathExtension().lastPathComponent + ".png")
        do {
            try ctx.writePNGRepresentation(of: m.cropped(to: rect), to: out, format: .L8, colorSpace: gray)
            print("\(path) ok")
        } catch { print("\(path) none") }
    }
}
