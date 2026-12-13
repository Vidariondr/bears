function hasExtension(sourcePath: string, extensions: string[]): boolean {
  const lower = sourcePath.toLowerCase()
  return extensions.some((ext) => lower.endsWith(ext))
}

/** Browsers can't decode AIFF, so the player isn't shown for it. */
export function isPreviewable(sourcePath: string): boolean {
  return !hasExtension(sourcePath, ['.aif', '.aiff', '.aifc'])
}

/** WAV and AIFF have no tags Bears can write, so they can't be accepted (the API refuses with 422). */
export function isAcceptable(sourcePath: string): boolean {
  return !hasExtension(sourcePath, ['.wav', '.wave', '.aif', '.aiff', '.aifc'])
}
