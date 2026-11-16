import type { HistoryEntry } from '../../types';
import { diffRows, splitRows, type RowDiff } from './diffRows';

export type DotTone = 'agent' | 'human' | 'clear';

export type Change =
  | { kind: 'none' }
  | { kind: 'cleared'; removed: number }
  | { kind: 'same' }
  | { kind: 'diff'; diff: RowDiff };

export interface EntryView {
  entry: HistoryEntry;
  title: string;
  tone: DotTone;
  isCurrent: boolean;
  change: Change;
}

const ACTION_TITLES: Record<string, string> = {
  translated: 'Translated',
  edited: 'Edited',
  cleared: 'Cleared',
  wrote: 'Wrote',
  kept: 'Kept as is',
  flagged: 'Flagged',
  blocked: 'Blocked by prompt filter',
  rewrote: 'Rewrote',
  restored: 'Restored',
  fixed: 'Fixed',
  approved: 'Approved',
  sent_back: 'Sent back',
  picked: 'Picked an option',
  baseline: 'Kept the baseline',
  failed: 'Failed',
};

export function entryTitle(action: string): string {
  if (action in ACTION_TITLES) {
    return ACTION_TITLES[action];
  }
  if (!action) {
    return '';
  }
  return action.charAt(0).toUpperCase() + action.slice(1);
}

export function describeHistory(entries: HistoryEntry[]): EntryView[] {
  const newestWithTextIndex = entries.findIndex((e) => e.text !== null);
  const currentValid = newestWithTextIndex !== -1 && entries[newestWithTextIndex].text !== '';

  const changes: Change[] = new Array(entries.length);
  let lastText: string | null = null;
  let lastNonEmpty: string | null = null;

  for (let i = entries.length - 1; i >= 0; i--) {
    const text = entries[i].text;
    if (text === null) {
      changes[i] = { kind: 'none' };
    } else if (text === '') {
      const removed = lastText === null || lastText === '' ? 0 : splitRows(lastText).length;
      changes[i] = { kind: 'cleared', removed };
      lastText = '';
    } else {
      const diff = diffRows(lastNonEmpty, text);
      if (lastNonEmpty !== null && diff.added === 0 && diff.removed === 0) {
        changes[i] = { kind: 'same' };
      } else {
        changes[i] = { kind: 'diff', diff };
      }
      lastText = text;
      lastNonEmpty = text;
    }
  }

  return entries.map((entry, i) => ({
    entry,
    title: entryTitle(entry.action),
    tone: entry.text === '' ? 'clear' : entry.stage === 'human' || entry.author === 'human' ? 'human' : 'agent',
    // The newest entry is the line's state now: a check that kept the text (no text of its own) confirms it.
    isCurrent: currentValid && i === 0,
    change: changes[i],
  }));
}

export function statOf(view: EntryView): { added: number; removed: number } {
  if (view.change.kind === 'diff') {
    return { added: view.change.diff.added, removed: view.change.diff.removed };
  }
  if (view.change.kind === 'cleared') {
    return { added: 0, removed: view.change.removed };
  }
  return { added: 0, removed: 0 };
}
