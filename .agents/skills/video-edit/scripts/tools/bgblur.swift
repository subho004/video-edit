// Reads raw BGRA frames (W x H) on stdin, blurs everything except the person (Apple Vision person
// segmentation, temporally smoothed), writes raw BGRA frames on stdout.
import Foundation
import Vision
import CoreImage
import CoreVideo
import CoreGraphics

let args = CommandLine.arguments
let W = Int(args[1])!, H = Int(args[2])!
let blurRadius = Double(args.count > 3 ? args[3] : "16")!
let quality = (args.count > 4 && args[4] == "fast") ? VNGeneratePersonSegmentationRequest.QualityLevel.balanced : .accurate
let frameBytes = W * H * 4
let ctx = CIContext(options: [.workingColorSpace: CGColorSpace(name: CGColorSpace.sRGB)!])
let cs = CGColorSpace(name: CGColorSpace.sRGB)!
let stdin = FileHandle.standardInput, stdout = FileHandle.standardOutput

func readExact(_ n: Int) -> Data? {
    var d = Data(capacity: n)
    while d.count < n {
        let c = stdin.readData(ofLength: n - d.count)
        if c.isEmpty { return nil }
        d.append(c)
    }
    return d
}
var pb: CVPixelBuffer?
CVPixelBufferCreate(nil, W, H, kCVPixelFormatType_32BGRA, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &pb)
var outPB: CVPixelBuffer?
CVPixelBufferCreate(nil, W, H, kCVPixelFormatType_32BGRA, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &outPB)
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = quality
req.outputPixelFormat = kCVPixelFormatType_OneComponent8
var prevMask: CIImage? = nil
let full = CGRect(x: 0, y: 0, width: W, height: H)

while let data = readExact(frameBytes) {
    CVPixelBufferLockBaseAddress(pb!, [])
    let base = CVPixelBufferGetBaseAddress(pb!)!, bpr = CVPixelBufferGetBytesPerRow(pb!)
    data.withUnsafeBytes { src in
        for y in 0..<H { memcpy(base + y * bpr, src.baseAddress! + y * W * 4, W * 4) }
    }
    CVPixelBufferUnlockBaseAddress(pb!, [])
    let img = CIImage(cvPixelBuffer: pb!)
    let handler = VNImageRequestHandler(cvPixelBuffer: pb!, options: [:])
    try? handler.perform([req])
    var mask: CIImage
    if let m = req.results?.first?.pixelBuffer {
        var mi = CIImage(cvPixelBuffer: m)
        mi = mi.transformed(by: CGAffineTransform(scaleX: CGFloat(W) / mi.extent.width, y: CGFloat(H) / mi.extent.height))
        // soften edge slightly, then temporal blend to cut flicker
        mi = mi.clampedToExtent().applyingGaussianBlur(sigma: 2.0).cropped(to: full)
        if let p = prevMask {
            let f = CIFilter(name: "CIDissolveTransition")!
            f.setValue(p, forKey: kCIInputImageKey); f.setValue(mi, forKey: kCIInputTargetImageKey); f.setValue(0.6, forKey: kCIInputTimeKey)
            mi = f.outputImage!.cropped(to: full)
        }
        mask = mi
    } else { mask = prevMask ?? CIImage(color: .white).cropped(to: full) }
    prevMask = mask
    let bg = img.clampedToExtent().applyingGaussianBlur(sigma: blurRadius).cropped(to: full)
    let comp = CIFilter(name: "CIBlendWithMask")!
    comp.setValue(img, forKey: kCIInputImageKey); comp.setValue(bg, forKey: kCIInputBackgroundImageKey); comp.setValue(mask, forKey: kCIInputMaskImageKey)
    ctx.render(comp.outputImage!, to: outPB!, bounds: full, colorSpace: cs)
    CVPixelBufferLockBaseAddress(outPB!, .readOnly)
    let ob = CVPixelBufferGetBaseAddress(outPB!)!, obpr = CVPixelBufferGetBytesPerRow(outPB!)
    var out = Data(count: frameBytes)
    out.withUnsafeMutableBytes { dst in for y in 0..<H { memcpy(dst.baseAddress! + y * W * 4, ob + y * obpr, W * 4) } }
    CVPixelBufferUnlockBaseAddress(outPB!, .readOnly)
    stdout.write(out)
}
