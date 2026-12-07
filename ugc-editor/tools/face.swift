// face <image>...  ->  one line per image: "<path> browTop chin x0 x1" in pixels (top-left origin), largest face;
// "<path> none" when no face is found. Apple Vision face landmarks. Compiled by the editor on first use.
import Foundation
import Vision
import AppKit

for path in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("\(path) none"); continue }
    let W = CGFloat(cg.width), H = CGFloat(cg.height)
    let req = VNDetectFaceLandmarksRequest()
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    guard let faces = req.results, let f = faces.max(by: { $0.boundingBox.width < $1.boundingBox.width }) else {
        print("\(path) none"); continue
    }
    let bb = f.boundingBox
    func pts(_ r: VNFaceLandmarkRegion2D?) -> [CGPoint] {
        guard let r = r else { return [] }
        return r.normalizedPoints.map { CGPoint(x: (bb.origin.x + $0.x * bb.width) * W, y: (1 - (bb.origin.y + $0.y * bb.height)) * H) }
    }
    let brows = pts(f.landmarks?.leftEyebrow) + pts(f.landmarks?.rightEyebrow)
    let contour = pts(f.landmarks?.faceContour)
    let top = brows.map { $0.y }.min() ?? (1 - bb.maxY) * H
    let chin = contour.map { $0.y }.max() ?? (1 - bb.minY) * H
    print("\(path) \(Int(top)) \(Int(chin)) \(Int(bb.minX * W)) \(Int(bb.maxX * W))")
}
