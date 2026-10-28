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

const numbered = (count: number) => Array.from({ length: count }, (_, i) => `line ${i}`).join('\n');

test('above 3,000 lines in either text the whole text is one deleted and one added block', () => {
  const big = numbered(3001);
  const edited = big.replace('line 1500', 'line 1500 changed');
  expect(promptMarks(big, edited)).toEqual([{ kind: 'del', text: big }, { kind: 'ins', text: edited }]);
  expect(promptMarks(numbered(10), big)).toEqual([{ kind: 'del', text: numbered(10) }, { kind: 'ins', text: big }]);
  expect(promptMarks(big, numbered(10))).toEqual([{ kind: 'del', text: big }, { kind: 'ins', text: numbered(10) }]);
});

test('3,000 lines are still compared line by line', () => {
  const big = numbered(3000);
  const parts = promptMarks(big, big.replace('line 1500', 'line 1500 changed'));
  expect(parts.some((p) => p.kind === 'same' && p.text.startsWith('line 0\n'))).toBe(true);
  expect(parts.filter((p) => p.kind === 'ins').map((p) => p.text).join('')).toContain('changed');
});

test('a bounded comparison still reconstructs both texts', () => {
  const big = numbered(3500);
  const edited = big.replace('line 7\n', '');
  const parts = promptMarks(big, edited);
  expect(parts.filter((p) => p.kind !== 'ins').map((p) => p.text).join('')).toBe(big);
  expect(parts.filter((p) => p.kind !== 'del').map((p) => p.text).join('')).toBe(edited);
});
