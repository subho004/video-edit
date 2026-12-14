// person_mask <in.png|jpg> <out_mask.png> : Apple Vision person segmentation (accurate), mask scaled to the input size.
import Vision
import Foundation
import CoreGraphics
import ImageIO
import CoreImage
let a = CommandLine.arguments
guard a.count >= 3, let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: a[1]) as CFURL, nil),
      let cg = CGImageSourceCreateImageAtIndex(src, 0, nil) else { FileHandle.standardError.write(Data("usage: person_mask in out\n".utf8)); exit(2) }
let req = VNGeneratePersonSegmentationRequest(); req.qualityLevel = .accurate; req.outputPixelFormat = kCVPixelFormatType_OneComponent8
try! VNImageRequestHandler(cgImage: cg).perform([req])
guard let buf = req.results?.first?.pixelBuffer else { FileHandle.standardError.write(Data("no person found\n".utf8)); exit(3) }
let ci = CIImage(cvPixelBuffer: buf)
let sc = ci.transformed(by: CGAffineTransform(scaleX: CGFloat(cg.width) / ci.extent.width, y: CGFloat(cg.height) / ci.extent.height))
let out = CIContext().createCGImage(sc, from: CGRect(x: 0, y: 0, width: cg.width, height: cg.height), format: .L8, colorSpace: CGColorSpaceCreateDeviceGray())!
let d = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, "public.png" as CFString, 1, nil)!
CGImageDestinationAddImage(d, out, nil); CGImageDestinationFinalize(d)
