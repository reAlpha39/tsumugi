import { expect, test } from 'vitest';
import { promptMarks } from './promptMarks';

test('an added sentence is one ins part between same parts', () => {
  const parts = promptMarks('A\nB\nC', 'A\nB\nNew.\nC');
  expect(parts.filter((p) => p.kind === 'ins').map((p) => p.text).join('')).toContain('New.');
  expect(parts.some((p) => p.kind === 'del')).toBe(false);
});

test('a deleted phrase inside a line stays as a del part', () => {
  const parts = promptMarks('Upcoming lines (context only):', 'Upcoming lines:');
  expect(parts.filter((p) => p.kind === 'del').map((p) => p.text).join('')).toContain('(context only)');
});

test('two 28,500-character prompts differing in one line are marked in under 200 ms', () => {
  const big = Array.from({ length: 500 }, (_, i) => `line ${i} ${'x'.repeat(50)}`).join('\n');
  const t = performance.now();
  promptMarks(big, big.replace('line 250', 'line 250 changed'));
  expect(performance.now() - t).toBeLessThan(200);
});

test('identical prompts are one same part', () => {
  expect(promptMarks('x\ny', 'x\ny')).toEqual([{ kind: 'same', text: 'x\ny' }]);
  expect(promptMarks('', '')).toEqual([{ kind: 'same', text: '' }]);
});

test.each([
  ['', 'a'], ['a', ''], ['a', 'a\n'], ['a\n', 'a'],
  ['A\nB\nC', 'A\nB\nNew.\nC'], ['A\nB\nC', 'A\nC'],
  ['\na\n\nb\n', 'a\n\nc\n'], ['a\nb', 'x\na\nb\ny'],
  ['a\nb\na', 'a\na\nb'], ['a\nb', 'c\nd'],
])('reconstructs saved and edited exactly: %j -> %j', (saved, edited) => {
  const parts = promptMarks(saved, edited);
  expect(parts.filter((p) => p.kind !== 'ins').map((p) => p.text).join('')).toBe(saved);
  expect(parts.filter((p) => p.kind !== 'del').map((p) => p.text).join('')).toBe(edited);
});

test('large changed runs are emitted whole', () => {
  const before = 'shared ' + 'a'.repeat(1993);
  const after = 'shared ' + 'b'.repeat(1993);
  expect(promptMarks(before, after)).toEqual([{ kind: 'del', text: before }, { kind: 'ins', text: after }]);
});
