// On-screen text in video frames, with macOS Vision.
// usage: ocr <image> [<image> ...]
// prints one JSON line per image: {"file": ..., "lines": [{"text", "conf", "x", "y", "w", "h"}]}
// x, y, w, h are fractions of the frame, y measured from the top.
import Foundation
import Vision
import AppKit

for path in CommandLine.arguments.dropFirst() {
    var lines: [[String: Any]] = []
    if let img = NSImage(contentsOfFile: path),
       let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) {
        let req = VNRecognizeTextRequest()
        req.recognitionLevel = .accurate
        req.usesLanguageCorrection = true
        try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
        for o in req.results ?? [] {
            guard let c = o.topCandidates(1).first else { continue }
            let b = o.boundingBox
            lines.append(["text": c.string, "conf": c.confidence, "x": b.minX, "y": 1 - b.maxY,
                          "w": b.width, "h": b.height])
        }
    }
    let d = try! JSONSerialization.data(withJSONObject: ["file": path, "lines": lines])
    print(String(data: d, encoding: .utf8)!)
}
