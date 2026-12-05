import type { StyleGuideHistoryItem } from '../../types'
import { shortDate } from './dates'

/** The style guide's paragraphs: split at blank lines (spaces allowed), trimmed, empty ones dropped. */
export const guideBlocks = (text: string): string[] =>
  text.split(/\n\s*\n/).map((block) => block.trim()).filter(Boolean)

/** Code points, as the server's `len`. */
export const charCount = (text: string): number => [...text].length

export const meterLabel = (count: number, cut: number): string =>
  `${count.toLocaleString('en-US')} of ${cut.toLocaleString('en-US')} characters`

/** The owner's rule lines as the server reads them: stripped, a leading dash dropped, each one a "- " line. */
export const toRules = (text: string): string[] =>
  text
    .split('\n')
    .map((line) => line.trim())
    .map((line) => (line.startsWith('- ') ? line.slice(2).trim() : line.replace(/^-+/, '').trim()))
    .filter(Boolean)
    .map((body) => `- ${body}`)

/** What a History entry says: a restore names the version it brought back, else the server's label. */
export function historyLabel(item: StyleGuideHistoryItem, now?: Date): string {
  if (item.type !== 'version' || item.event !== 'restore') return item.label
  return item.restored_from_at ? `Restored the ${shortDate(item.restored_from_at, now)} version` : 'Restored an earlier version'
}

/** Only a version that changed lines opens. */
export const canOpen = (item: StyleGuideHistoryItem): boolean =>
  item.type === 'version' && (item.added.length > 0 || item.removed.length > 0)
