import { diffWords, type DiffPart } from '../lines/diffWords';

// The line comparison fills a table of lines x lines; past this it is emitted as one block instead.
const MAX_LINES = 3000;

export function promptMarks(saved: string, edited: string): DiffPart[] {
  if (saved === edited) return [{ kind: 'same', text: saved }];

  // Retain each newline with its preceding line so both texts reconstruct exactly.
  const before = saved.match(/[^\n]*\n|[^\n]+$/g) ?? [];
  const after = edited.match(/[^\n]*\n|[^\n]+$/g) ?? [];
  if (before.length > MAX_LINES || after.length > MAX_LINES) {
    const whole: DiffPart[] = [{ kind: 'del', text: saved }, { kind: 'ins', text: edited }];
    return whole.filter((part) => part.text);
  }
  const stride = after.length + 1;
  const lcs = new Uint32Array((before.length + 1) * stride);
  for (let i = before.length - 1; i >= 0; i--) {
    for (let j = after.length - 1; j >= 0; j--) {
      lcs[i * stride + j] = before[i] === after[j]
        ? 1 + lcs[(i + 1) * stride + j + 1]
        : Math.max(lcs[(i + 1) * stride + j], lcs[i * stride + j + 1]);
    }
  }

  const parts: DiffPart[] = [];
  const append = (part: DiffPart) => {
    if (!part.text) return;
    const last = parts[parts.length - 1];
    if (last?.kind === part.kind) last.text += part.text;
    else parts.push({ ...part });
  };
  let i = 0;
  let j = 0;
  let removed = '';
  let added = '';
  const flush = () => {
    if (removed.length < 2000 && added.length < 2000) {
      diffWords(removed, added).forEach(append);
    } else {
      append({ kind: 'del', text: removed });
      append({ kind: 'ins', text: added });
    }
    removed = '';
    added = '';
  };
  while (i < before.length || j < after.length) {
    if (i < before.length && j < after.length && before[i] === after[j]) {
      flush();
      append({ kind: 'same', text: before[i] });
      i++;
      j++;
    } else if (i < before.length && (j === after.length || lcs[(i + 1) * stride + j] >= lcs[i * stride + j + 1])) {
      removed += before[i++];
    } else {
      added += after[j++];
    }
  }
  flush();
  return parts;
}
