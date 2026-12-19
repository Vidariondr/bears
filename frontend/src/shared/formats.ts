/** Browsers can't decode AIFF, so the preview player isn't offered for it. */
export function isPreviewable(fileName: string): boolean {
  const lower = fileName.toLowerCase()
  return !['.aif', '.aiff', '.aifc'].some((ext) => lower.endsWith(ext))
}
