export type DiffPart = {
  kind: 'same' | 'del' | 'ins';
  text: string;
};

// A placeholder, a run of spaces, a word (it's and Tsuki-nee are one), or a run of one punctuation mark.
const TOKEN_REGEX =
  /\[\[T\d+\]\]|\s+|[\p{L}\p{N}\p{M}]+(?:['’-][\p{L}\p{N}\p{M}]+)*|([^\s\p{L}\p{N}\p{M}])(?:(?!\[\[T\d+\]\])\1)*/gu;
const HAS_WORD = /[\p{L}\p{N}\p{M}]/u;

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

  // One shared word outweighs every shared space and mark, so those never pull the match off a word.
  const wordWeight = Math.min(n, m) + 1;
  const stride = m + 1;
  const dp = new Int32Array((n + 1) * stride);

  for (let i = n - 1; i >= 0; i--) {
    const row = i * stride;
    const nextRow = (i + 1) * stride;
    for (let j = m - 1; j >= 0; j--) {
      if (tokensA[i] === tokensB[j]) {
        dp[row + j] = (HAS_WORD.test(tokensA[i]) ? wordWeight : 1) + dp[nextRow + (j + 1)];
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

  // Spaces and punctuation between two changes join them, so a changed phrase is one highlight.
  const parts: DiffPart[] = [];
  let del = '';
  let ins = '';
  const flush = () => {
    if (del) parts.push({ kind: 'del', text: del });
    if (ins) parts.push({ kind: 'ins', text: ins });
    del = '';
    ins = '';
  };
  merged.forEach((part, k) => {
    const joins = part.kind === 'same' && k > 0 && k < merged.length - 1 && !HAS_WORD.test(part.text);
    if (part.kind === 'same' && !joins) {
      // A space both sides end with is not a change; leave it outside the highlight.
      const tail = del.match(/\s+$/)?.[0] ?? '';
      const shared = tail !== '' && ins.endsWith(tail) ? tail : '';
      del = del.slice(0, del.length - shared.length);
      ins = ins.slice(0, ins.length - shared.length);
      flush();
      parts.push({ kind: 'same', text: shared + part.text });
      return;
    }
    if (part.kind !== 'ins') del += part.text;
    if (part.kind !== 'del') ins += part.text;
  });
  flush();

  return parts;
}
