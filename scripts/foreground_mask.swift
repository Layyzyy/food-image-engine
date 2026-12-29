import CoreImage
import Foundation
import Vision

func makeMask(input: URL, output: URL) throws {
    let request = VNGenerateForegroundInstanceMaskRequest()
    let handler = VNImageRequestHandler(url: input)
    try handler.perform([request])
    guard let observation = request.results?.first, !observation.allInstances.isEmpty else {
        throw NSError(domain: "Farzii", code: 1, userInfo: [
            NSLocalizedDescriptionKey: "No foreground detected. Supply a reviewed grayscale mask."
        ])
    }

    let buffer = try observation.generateScaledMaskForImage(
        forInstances: observation.allInstances,
        from: handler
    )
    let image = CIImage(cvPixelBuffer: buffer)
    try CIContext().writePNGRepresentation(
        of: image,
        to: output,
        format: .L8,
        colorSpace: CGColorSpaceCreateDeviceGray()
    )
}

do {
    guard CommandLine.arguments.count == 3 else {
        throw NSError(domain: "Farzii", code: 2, userInfo: [
            NSLocalizedDescriptionKey: "Usage: swift scripts/foreground_mask.swift INPUT MASK"
        ])
    }
    try makeMask(
        input: URL(fileURLWithPath: CommandLine.arguments[1]),
        output: URL(fileURLWithPath: CommandLine.arguments[2])
    )
} catch {
    FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
    exit(1)
}
