export type DiffPart = {
  kind: 'same' | 'del' | 'ins';
  text: string;
};

const TOKEN_REGEX = /\[\[T\d+\]\]|\s+|(?:(?!\[\[T\d+\]\])\S)+/g;

export function diffWords(before: string, after: string): DiffPart[] {
  if (before === after) {
    return before.length > 0 ? [{ kind: 'same', text: before }] : [];
  }

  const tokensA = before.match(TOKEN_REGEX) ?? [];
  const tokensB = after.match(TOKEN_REGEX) ?? [];

  const n = tokensA.length;
  const m = tokensB.length;

  if (n === 0 && m === 0) {
    return [];
  }
  if (n === 0) {
    return [{ kind: 'ins', text: after }];
  }
  if (m === 0) {
    return [{ kind: 'del', text: before }];
  }

  const stride = m + 1;
  const dp = new Int32Array((n + 1) * stride);

  for (let i = n - 1; i >= 0; i--) {
    const row = i * stride;
    const nextRow = (i + 1) * stride;
    for (let j = m - 1; j >= 0; j--) {
      if (tokensA[i] === tokensB[j]) {
        dp[row + j] = 1 + dp[nextRow + (j + 1)];
      } else {
        const dropA = dp[nextRow + j];
        const dropB = dp[row + (j + 1)];
        dp[row + j] = dropA >= dropB ? dropA : dropB;
      }
    }
  }

  const rawParts: DiffPart[] = [];
  let i = 0;
  let j = 0;

  while (i < n || j < m) {
    if (i < n && j < m && tokensA[i] === tokensB[j]) {
      rawParts.push({ kind: 'same', text: tokensA[i] });
      i++;
      j++;
    } else if (i < n && (j === m || dp[(i + 1) * stride + j] >= dp[i * stride + (j + 1)])) {
      rawParts.push({ kind: 'del', text: tokensA[i] });
      i++;
    } else {
      rawParts.push({ kind: 'ins', text: tokensB[j] });
      j++;
    }
  }

  const merged: DiffPart[] = [];
  for (const part of rawParts) {
    if (part.text === '') continue;
    const last = merged[merged.length - 1];
    if (last && last.kind === part.kind) {
      last.text += part.text;
    } else {
      merged.push({ kind: part.kind, text: part.text });
    }
  }

  return merged;
}
