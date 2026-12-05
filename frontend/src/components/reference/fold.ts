/** Search folding: fullwidth letters and case compare equal. */
export function fold(text: string): string {
  return text.normalize('NFKC').toLowerCase()
}
