import { describe, expect, it } from 'vitest';
import { diffRows, splitRows } from './diffRows';

describe('diffRows', () => {
  it('splitRows', () => {
    expect(splitRows('a\r\nb\rc\nd')).toEqual(['a', 'b', 'c', 'd']);
    expect(splitRows('')).toEqual(['']);
    expect(splitRows('a\n\nb')).toEqual(['a', '', 'b']);
  });

  it('a first text is all additions', () => {
    const result = diffRows(null, 'a\n\nb');
    expect(result.added).toBe(3);
    expect(result.removed).toBe(0);
    expect(result.rows).toEqual([
      { kind: 'add', text: 'a', words: null },
      { kind: 'add', text: '', words: null },
      { kind: 'add', text: 'b', words: null },
    ]);
  });

  it('a one-row change is a removed and an added row with their words', () => {
    const result = diffRows('Get back!', 'Get out!');
    expect(result.added).toBe(1);
    expect(result.removed).toBe(1);
    expect(result.rows).toEqual([
      {
        kind: 'del',
        text: 'Get back!',
        words: [
          { kind: 'same', text: 'Get ' },
          { kind: 'del', text: 'back' },
          { kind: 'same', text: '!' },
        ],
      },
      {
        kind: 'add',
        text: 'Get out!',
        words: [
          { kind: 'same', text: 'Get ' },
          { kind: 'ins', text: 'out' },
          { kind: 'same', text: '!' },
        ],
      },
    ]);
  });

  it('placeholders stay whole in the words', () => {
    const result = diffRows('[[T0]]a', '[[T1]]a');
    expect(result.rows).toEqual([
      {
        kind: 'del',
        text: '[[T0]]a',
        words: [
          { kind: 'del', text: '[[T0]]' },
          { kind: 'same', text: 'a' },
        ],
      },
      {
        kind: 'add',
        text: '[[T1]]a',
        words: [
          { kind: 'ins', text: '[[T1]]' },
          { kind: 'same', text: 'a' },
        ],
      },
    ]);
  });

  it('an unchanged row stays between the changed ones as context', () => {
    const result = diffRows('One\nTwo\nThree', 'One\nTwo more\nThree');
    expect(result.added).toBe(1);
    expect(result.removed).toBe(1);
    expect(result.rows.map((r) => r.kind)).toEqual(['same', 'del', 'add', 'same']);
    expect(result.rows[0].words).toBeNull();
    expect(result.rows[3].words).toBeNull();
    expect(result.rows[1].words).toEqual([{ kind: 'same', text: 'Two' }]);
    expect(result.rows[2].words).toEqual([
      { kind: 'same', text: 'Two' },
      { kind: 'ins', text: ' more' },
    ]);
  });

  it('a row added at the end and a row removed in the middle have no words', () => {
    const resAdd = diffRows('One', 'One\nTwo');
    expect(resAdd.added).toBe(1);
    expect(resAdd.removed).toBe(0);
    expect(resAdd.rows.map((r) => r.kind)).toEqual(['same', 'add']);
    expect(resAdd.rows[1].words).toBeNull();

    const resDel = diffRows('a\nb\nc', 'a\nc');
    expect(resDel.added).toBe(0);
    expect(resDel.removed).toBe(1);
    expect(resDel.rows.map((r) => r.kind)).toEqual(['same', 'del', 'same']);
    expect(resDel.rows[1].words).toBeNull();
  });

  it('rows are paired in order inside a change run', () => {
    const res1 = diffRows('x\na\nb', 'x\nc');
    expect(
      res1.rows.map((r) => [r.kind, r.text, r.words !== null]),
    ).toEqual([
      ['same', 'x', false],
      ['del', 'a', true],
      ['del', 'b', false],
      ['add', 'c', true],
    ]);

    const res2 = diffRows('x\na', 'x\nb\nc');
    expect(
      res2.rows.map((r) => [r.kind, r.text, r.words !== null]),
    ).toEqual([
      ['same', 'x', false],
      ['del', 'a', true],
      ['add', 'b', true],
      ['add', 'c', false],
    ]);
  });

  it('line endings do not make a change', () => {
    const result = diffRows('a\r\nb', 'a\nb');
    expect(result.added).toBe(0);
    expect(result.removed).toBe(0);
    expect(result.rows).toEqual([
      { kind: 'same', text: 'a', words: null },
      { kind: 'same', text: 'b', words: null },
    ]);
  });

  it('the rows reproduce both texts', () => {
    const pairs: [string, string][] = [
      ['a\nb\nc', 'c\nb\na'],
      ['one\ntwo', 'one\n\ntwo\nthree'],
      ['x', 'x'],
      ['p\nq', 'r'],
    ];

    for (const [before, after] of pairs) {
      const result = diffRows(before, after);

      const reconstructedBefore = result.rows
        .filter((r) => r.kind === 'same' || r.kind === 'del')
        .map((r) => r.text)
        .join('\n');
      expect(reconstructedBefore).toBe(splitRows(before).join('\n'));

      const reconstructedAfter = result.rows
        .filter((r) => r.kind === 'same' || r.kind === 'add')
        .map((r) => r.text)
        .join('\n');
      expect(reconstructedAfter).toBe(splitRows(after).join('\n'));
    }
  });
});
