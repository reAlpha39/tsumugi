import { describe, expect, test } from 'vitest';
import { historyEntry } from '../../test/factories';
import type { HistoryEntry } from '../../types';
import {
  describeHistory,
  entryTitle,
  statOf,
} from './historyModel';

describe('entryTitle', () => {
  test('maps known actions and capitalises others, keeping empty string empty', () => {
    expect(entryTitle('translated')).toBe('Translated');
    expect(entryTitle('edited')).toBe('Edited');
    expect(entryTitle('cleared')).toBe('Cleared');
    expect(entryTitle('wrote')).toBe('Wrote');
    expect(entryTitle('kept')).toBe('Kept as is');
    expect(entryTitle('flagged')).toBe('Flagged');
    expect(entryTitle('blocked')).toBe('Blocked by prompt filter');
    expect(entryTitle('rewrote')).toBe('Rewrote');
    expect(entryTitle('restored')).toBe('Restored');
    expect(entryTitle('fixed')).toBe('Fixed');
    expect(entryTitle('approved')).toBe('Approved');
    expect(entryTitle('sent_back')).toBe('Sent back');
    expect(entryTitle('picked')).toBe('Picked an option');
    expect(entryTitle('baseline')).toBe('Kept the baseline');
    expect(entryTitle('failed')).toBe('Failed');
    expect(entryTitle('copied')).toBe('Copied');
    expect(entryTitle('')).toBe('');
    expect(entryTitle('custom_action')).toBe('Custom_action');
  });
});

describe('describeHistory - tone', () => {
  test('assigns agent, human, or clear tone based on stage and empty text', () => {
    const e = historyEntry;

    const views = describeHistory([
      e({ stage: 'draft' }),
      e({ stage: 'qc', author: 'rule' }),
      e({ stage: 'human', author: 'human', action: 'edited' }),
      e({ stage: 'human', text: '' }),
      e({ stage: 'draft', text: '' }),
      e({ stage: 'review', action: 'kept', text: null }),
      e({ stage: 'spot-check', author: 'human', text: null }),
      e({ stage: 'fluency', action: 'rewrote' }),
    ]);

    expect(views.map((v) => v.tone)).toEqual([
      'agent',
      'agent',
      'human',
      'clear',
      'clear',
      'agent',
      'human',
      'agent',
    ]);
  });
});

describe('describeHistory - isCurrent', () => {
  function makeWithTexts(texts: (string | null)[]): HistoryEntry[] {
    return texts.map((text, i) => historyEntry({ id: String(i + 1), text }));
  }

  test('marks the newest entry as current while the line has text', () => {
    expect(describeHistory([])).toEqual([]);

    expect(describeHistory(makeWithTexts(['B', 'A'])).map((v) => v.isCurrent)).toEqual([
      true,
      false,
    ]);

    // a check that kept the text (null) is the newest state, so it carries Current
    expect(describeHistory(makeWithTexts([null, 'A'])).map((v) => v.isCurrent)).toEqual([
      true,
      false,
    ]);

    // the line is empty now: nothing is current, however the newer checks read
    expect(describeHistory(makeWithTexts([null, '', 'A'])).map((v) => v.isCurrent)).toEqual([
      false,
      false,
      false,
    ]);

    expect(describeHistory(makeWithTexts(['', 'A'])).map((v) => v.isCurrent)).toEqual([
      false,
      false,
    ]);

    expect(describeHistory(makeWithTexts(['C', '', 'A'])).map((v) => v.isCurrent)).toEqual([
      true,
      false,
      false,
    ]);

    expect(describeHistory(makeWithTexts([null])).map((v) => v.isCurrent)).toEqual([
      false,
    ]);
  });
});

describe('describeHistory - diff and changes', () => {
  function makeWithTexts(texts: (string | null)[]): HistoryEntry[] {
    return texts.map((text, i) => historyEntry({ id: String(i + 1), text }));
  }

  test('a first text is a diff of additions', () => {
    const views = describeHistory(makeWithTexts(['Hi\nthere']));
    expect(views[0].change.kind).toBe('diff');
    if (views[0].change.kind === 'diff') {
      expect(views[0].change.diff.rows.every((r) => r.kind === 'add')).toBe(true);
    }
    expect(statOf(views[0])).toEqual({ added: 2, removed: 0 });
  });

  test('an edit is a diff against the older text', () => {
    const views = describeHistory(makeWithTexts(['Get out!', 'Get back!']));
    expect(views[0].change.kind).toBe('diff');
    expect(statOf(views[0])).toEqual({ added: 1, removed: 1 });
    if (views[0].change.kind === 'diff') {
      expect(views[0].change.diff.rows[0]).toMatchObject({ kind: 'del', text: 'Get back!' });
    }
    expect(views[1].change.kind).toBe('diff');
    expect(statOf(views[1])).toEqual({ added: 1, removed: 0 });
  });

  test('a draft after a clear is compared with the draft before it', () => {
    const views = describeHistory(makeWithTexts(['Get out!', '', 'Get back!']));
    expect(views[0].change.kind).toBe('diff');
    if (views[0].change.kind === 'diff') {
      expect(views[0].change.diff.rows.map((r) => ({ kind: r.kind, text: r.text }))).toEqual([
        { kind: 'del', text: 'Get back!' },
        { kind: 'add', text: 'Get out!' },
      ]);
    }
    expect(views[1].change).toEqual({ kind: 'cleared', removed: 1 });
    expect(views[2].change.kind).toBe('diff');
  });

  test('a clear removes the rows of the text before it', () => {
    const views = describeHistory(makeWithTexts(['', 'a\nb']));
    expect(views[0].change).toEqual({ kind: 'cleared', removed: 2 });
    expect(statOf(views[0])).toEqual({ added: 0, removed: 2 });
  });

  test('a clear with nothing before it, or after another clear, removed nothing', () => {
    const views1 = describeHistory(makeWithTexts(['']));
    expect(views1[0].change).toEqual({ kind: 'cleared', removed: 0 });
    expect(statOf(views1[0])).toEqual({ added: 0, removed: 0 });

    const views2 = describeHistory(makeWithTexts(['', '', 'a']));
    expect(views2[0].change).toEqual({ kind: 'cleared', removed: 0 });
    expect(statOf(views2[0])).toEqual({ added: 0, removed: 0 });
    expect(views2[1].change).toEqual({ kind: 'cleared', removed: 1 });
    expect(statOf(views2[1])).toEqual({ added: 0, removed: 1 });
  });

  test('a draft after a clear with nothing before it is a first text', () => {
    const views = describeHistory(makeWithTexts(['A', '']));
    expect(views[0].change.kind).toBe('diff');
    if (views[0].change.kind === 'diff') {
      expect(views[0].change.diff.rows.every((r) => r.kind === 'add')).toBe(true);
    }
  });

  test('an equal text is No change', () => {
    const views1 = describeHistory(makeWithTexts(['Same', 'Same']));
    expect(views1[0].change).toEqual({ kind: 'same' });
    expect(statOf(views1[0])).toEqual({ added: 0, removed: 0 });

    const views2 = describeHistory(makeWithTexts(['A', '', 'A']));
    expect(views2[0].change).toEqual({ kind: 'same' });
  });

  test('line endings do not make a change', () => {
    const views = describeHistory(makeWithTexts(['a\nb', 'a\r\nb']));
    expect(views[0].change).toEqual({ kind: 'same' });
  });

  test('an entry with no text has no change and is skipped by the diffs', () => {
    const views = describeHistory(makeWithTexts(['B', null, 'A']));
    expect(views[1].change).toEqual({ kind: 'none' });
    expect(statOf(views[1])).toEqual({ added: 0, removed: 0 });
    expect(views[0].change.kind).toBe('diff');
    if (views[0].change.kind === 'diff') {
      expect(views[0].change.diff.rows.map((r) => ({ kind: r.kind, text: r.text }))).toEqual([
        { kind: 'del', text: 'A' },
        { kind: 'add', text: 'B' },
      ]);
    }
  });

  test('the views keep the entries', () => {
    const list = [
      historyEntry({ id: '1', text: 'newest' }),
      historyEntry({ id: '2', text: 'older' }),
    ];
    const views = describeHistory(list);
    expect(views.length).toBe(list.length);
    views.forEach((v, i) => {
      expect(v.entry).toBe(list[i]);
    });
  });
});
