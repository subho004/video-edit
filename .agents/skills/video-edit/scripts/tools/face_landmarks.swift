// face_landmarks img... : prints JSON lines with eye centres, nose, mouth and face box (pixels, origin top-left) per image.
import Vision
import Foundation
import CoreGraphics
import ImageIO
for p in CommandLine.arguments.dropFirst() {
  guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: p) as CFURL, nil), let cg = CGImageSourceCreateImageAtIndex(src, 0, nil) else { continue }
  let W = Double(cg.width), H = Double(cg.height)
  let req = VNDetectFaceLandmarksRequest(); try? VNImageRequestHandler(cgImage: cg).perform([req])
  guard let f = req.results?.first, let lm = f.landmarks else { print("{\"file\":\"\(p)\",\"face\":false}"); continue }
  let bb = f.boundingBox
  func c(_ r: VNFaceLandmarkRegion2D?) -> [Int] {
    guard let r = r else { return [0, 0] }; let pts = r.normalizedPoints
    let x = pts.map { Double($0.x) }.reduce(0, +) / Double(pts.count), y = pts.map { Double($0.y) }.reduce(0, +) / Double(pts.count)
    return [Int((Double(bb.minX) + x * Double(bb.width)) * W), Int((1 - (Double(bb.minY) + y * Double(bb.height))) * H)]
  }
  print("{\"file\":\"\(p)\",\"face\":true,\"size\":[\(cg.width),\(cg.height)],\"left_eye\":\(c(lm.leftEye)),\"right_eye\":\(c(lm.rightEye)),\"nose\":\(c(lm.nose)),\"mouth\":\(c(lm.outerLips)),\"box_x\":[\(Int(Double(bb.minX) * W)),\(Int(Double(bb.maxX) * W))]}")
}
