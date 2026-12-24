import { describe, expect, it } from 'vitest';
import { diffWords, type DiffPart } from './diffWords';

function join(parts: DiffPart[], kinds: ('same' | 'del' | 'ins')[]): string {
  return parts
    .filter((p) => kinds.includes(p.kind))
    .map((p) => p.text)
    .join('');
}

describe('diffWords', () => {
  it('returns identical text as a single same part', () => {
    const text = 'Senpai, late again?';
    expect(diffWords(text, text)).toEqual([
      { kind: 'same', text: 'Senpai, late again?' },
    ]);
  });

  it('handles insertion correctly', () => {
    const parts = diffWords('late again?', "you're late again?");
    expect(parts).toEqual([
      { kind: 'ins', text: "you're " },
      { kind: 'same', text: 'late again?' },
    ]);
  });

  it('handles deletion correctly', () => {
    const parts = diffWords("you're late again?", 'late again?');
    expect(parts).toEqual([
      { kind: 'del', text: "you're " },
      { kind: 'same', text: 'late again?' },
    ]);
  });

  it('orders deletions before insertions on replacement', () => {
    const parts = diffWords('Get back!', 'Get out!');
    expect(parts).toEqual([
      { kind: 'same', text: 'Get ' },
      { kind: 'del', text: 'back' },
      { kind: 'ins', text: 'out' },
      { kind: 'same', text: '!' },
    ]);
  });

  it('keeps placeholders whole', () => {
    const parts1 = diffWords('[[T0]]"Get back!"', '[[T0]]"Get out!"');
    expect(parts1).toEqual([
      { kind: 'same', text: '[[T0]]"Get ' },
      { kind: 'del', text: 'back' },
      { kind: 'ins', text: 'out' },
      { kind: 'same', text: '!"' },
    ]);

    const parts2 = diffWords('[[T0]]a', '[[T1]]a');
    expect(parts2).toEqual([
      { kind: 'del', text: '[[T0]]' },
      { kind: 'ins', text: '[[T1]]' },
      { kind: 'same', text: 'a' },
    ]);
  });

  it('joins neighbouring changed words across the space between them', () => {
    expect(diffWords('I guess it is', 'so maybe it is')).toEqual([
      { kind: 'del', text: 'I guess' },
      { kind: 'ins', text: 'so maybe' },
      { kind: 'same', text: ' it is' },
    ]);
  });

  it('prefers a shared word over shared spaces', () => {
    const before = "\"What's this? Oh, 'Heikoroshi'... Apparently it's read 'Tsuwamono-goroshi.' Since it came up";
    const after = "\"Lemme see... 'Warrior Slayer'... Looks like it's pronounced Tsuwamono-goroshi. It came up";
    const parts = diffWords(before, after);
    expect(parts).toEqual([
      { kind: 'same', text: '"' },
      { kind: 'del', text: "What's this? Oh, 'Heikoroshi'... Apparently" },
      { kind: 'ins', text: "Lemme see... 'Warrior Slayer'... Looks like" },
      { kind: 'same', text: " it's " },
      { kind: 'del', text: "read '" },
      { kind: 'ins', text: 'pronounced ' },
      { kind: 'same', text: 'Tsuwamono-goroshi.' },
      { kind: 'del', text: "' Since it" },
      { kind: 'ins', text: ' It' },
      { kind: 'same', text: ' came up' },
    ]);
    expect(join(parts, ['same', 'del'])).toBe(before);
    expect(join(parts, ['same', 'ins'])).toBe(after);
  });

  it('leaves a word unmarked when only the punctuation around it changed', () => {
    expect(diffWords('"there for me, Tsuki-nee."', '"there for me."')).toEqual([
      { kind: 'same', text: '"there for me' },
      { kind: 'del', text: ', Tsuki-nee' },
      { kind: 'same', text: '."' },
    ]);
    expect(diffWords(`like, 'I get hot over you, Tsuki-nee~'?"`, 'like, I get hot over you~?"')).toEqual([
      { kind: 'same', text: 'like, ' },
      { kind: 'del', text: "'" },
      { kind: 'same', text: 'I get hot over you' },
      { kind: 'del', text: ", Tsuki-nee~'" },
      { kind: 'ins', text: '~' },
      { kind: 'same', text: '?"' },
    ]);
  });

  it('keeps contractions, hyphenated names and repeated marks whole', () => {
    expect(diffWords("it's Tsuki-nee...", "it'll Tsuki-chan.")).toEqual([
      { kind: 'del', text: "it's Tsuki-nee..." },
      { kind: 'ins', text: "it'll Tsuki-chan." },
    ]);
  });

  it('keeps a placeholder whole after a bracket', () => {
    expect(diffWords('[[[T0]]a', '[[[T1]]a')).toEqual([
      { kind: 'same', text: '[' },
      { kind: 'del', text: '[[T0]]' },
      { kind: 'ins', text: '[[T1]]' },
      { kind: 'same', text: 'a' },
    ]);
  });

  it('handles empty strings', () => {
    expect(diffWords('', '')).toEqual([]);
    expect(diffWords('something', '')).toEqual([
      { kind: 'del', text: 'something' },
    ]);
    expect(diffWords('', 'something')).toEqual([
      { kind: 'ins', text: 'something' },
    ]);
  });

  it('satisfies invariant on 400-word texts', () => {
    const words = [
      'apple', 'banana', 'cherry', 'date', 'elderberry',
      'fig', 'grape', 'honeydew', 'kiwi', 'lemon',
    ];
    const beforeWords: string[] = [];
    const afterWords: string[] = [];
    for (let i = 0; i < 400; i++) {
      const w = words[i % words.length] + i;
      beforeWords.push(w);
      if (i % 7 === 0) {
        afterWords.push(w + '_changed');
      } else {
        afterWords.push(w);
      }
    }
    const before = beforeWords.join(' ');
    const after = afterWords.join(' ');

    const parts = diffWords(before, after);

    expect(join(parts, ['same', 'del'])).toBe(before);
    expect(join(parts, ['same', 'ins'])).toBe(after);
  });
});
