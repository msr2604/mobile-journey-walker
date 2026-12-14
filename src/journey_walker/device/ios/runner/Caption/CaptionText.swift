import AppKit
import Foundation
import Vision

// caption-text IMAGE [PART]: the text in the bottom PART of a screenshot (0.04: VoiceOver's
// Caption Panel), on one line. Built once by the walker (journey_walker.device.ios.caption)
// with the Mac's own text recognition (Vision); nothing is installed. The strip is cut
// out and drawn larger on a wider dark margin first: text recognition misses a phrase of
// one character ("8") at its real size.
let args = CommandLine.arguments
guard args.count >= 2, let image = NSImage(contentsOfFile: args[1]),
      let screen = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else { exit(2) }
let part = args.count >= 3 ? (Double(args[2]) ?? 0.04) : 0.04
let height = max(1, Int(Double(screen.height) * part))
guard let strip = screen.cropping(to: CGRect(x: 0, y: screen.height - height,
                                             width: screen.width, height: height)) else { exit(2) }
let scale = 3, pad = height
let width = (strip.width + 2 * pad) * scale, tall = (strip.height + 2 * pad) * scale
guard let canvas = CGContext(data: nil, width: width, height: tall, bitsPerComponent: 8,
                             bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                             bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { exit(2) }
canvas.setFillColor(CGColor(gray: 0.07, alpha: 1))
canvas.fill(CGRect(x: 0, y: 0, width: width, height: tall))
canvas.interpolationQuality = .high
canvas.draw(strip, in: CGRect(x: pad * scale, y: pad * scale, width: strip.width * scale,
                              height: strip.height * scale))
guard let big = canvas.makeImage() else { exit(2) }
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
request.minimumTextHeight = 0
try VNImageRequestHandler(cgImage: big).perform([request])
let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
print(lines.joined(separator: " "))
