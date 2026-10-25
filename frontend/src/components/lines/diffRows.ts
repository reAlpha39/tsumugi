import { diffWords, type DiffPart } from './diffWords';

export type RowKind = 'same' | 'del' | 'add';

export interface DiffRow {
  kind: RowKind;
  text: string;
  words: DiffPart[] | null;
}

export interface RowDiff {
  rows: DiffRow[];
  added: number;
  removed: number;
}

export function splitRows(text: string): string[] {
  return text.split(/\r\n|\r|\n/);
}

export function diffRows(before: string | null, after: string): RowDiff {
  const rowsB = splitRows(after);

  if (before === null) {
    return {
      rows: rowsB.map((text) => ({ kind: 'add', text, words: null })),
      added: rowsB.length,
      removed: 0,
    };
  }

  const rowsA = splitRows(before);
  const n = rowsA.length;
  const m = rowsB.length;

  const stride = m + 1;
  const dp = new Int32Array((n + 1) * stride);

  for (let i = n - 1; i >= 0; i--) {
    const row = i * stride;
    const nextRow = (i + 1) * stride;
    for (let j = m - 1; j >= 0; j--) {
      if (rowsA[i] === rowsB[j]) {
        dp[row + j] = 1 + dp[nextRow + (j + 1)];
      } else {
        const dropA = dp[nextRow + j];
        const dropB = dp[row + (j + 1)];
        dp[row + j] = dropA >= dropB ? dropA : dropB;
      }
    }
  }

  const rows: DiffRow[] = [];
  let added = 0;
  let removed = 0;

  const changeRunDels: string[] = [];
  const changeRunAdds: string[] = [];

  function flushChangeRun(): void {
    if (changeRunDels.length === 0 && changeRunAdds.length === 0) {
      return;
    }

    const pairs = Math.min(changeRunDels.length, changeRunAdds.length);
    const pairWords: { delWords: DiffPart[]; insWords: DiffPart[] }[] = [];

    for (let k = 0; k < pairs; k++) {
      const parts = diffWords(changeRunDels[k], changeRunAdds[k]);
      pairWords.push({
        delWords: parts.filter((p) => p.kind === 'same' || p.kind === 'del'),
        insWords: parts.filter((p) => p.kind === 'same' || p.kind === 'ins'),
      });
    }

    for (let k = 0; k < changeRunDels.length; k++) {
      rows.push({
        kind: 'del',
        text: changeRunDels[k],
        words: k < pairs ? pairWords[k].delWords : null,
      });
      removed++;
    }

    for (let k = 0; k < changeRunAdds.length; k++) {
      rows.push({
        kind: 'add',
        text: changeRunAdds[k],
        words: k < pairs ? pairWords[k].insWords : null,
      });
      added++;
    }

    changeRunDels.length = 0;
    changeRunAdds.length = 0;
  }

  let i = 0;
  let j = 0;

  while (i < n || j < m) {
    if (i < n && j < m && rowsA[i] === rowsB[j]) {
      flushChangeRun();
      rows.push({ kind: 'same', text: rowsA[i], words: null });
      i++;
      j++;
    } else if (i < n && (j === m || dp[(i + 1) * stride + j] >= dp[i * stride + (j + 1)])) {
      changeRunDels.push(rowsA[i]);
      i++;
    } else {
      changeRunAdds.push(rowsB[j]);
      j++;
    }
  }

  flushChangeRun();

  return { rows, added, removed };
}
