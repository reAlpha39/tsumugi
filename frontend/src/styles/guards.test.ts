// @vitest-environment node
import { describe, it, expect } from 'vitest';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

describe('token usage guards', () => {
  const tokensCss = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8');
  expect(tokensCss.length).toBeGreaterThan(0);

  const srcDir = fileURLToPath(new URL('..', import.meta.url));
  const entries = readdirSync(srcDir, { recursive: true });

  const targetFiles: { relPath: string; content: string }[] = [];
  for (const entry of entries) {
    const relPath = entry.toString().replace(/\\/g, '/');
    if (relPath.startsWith('styles/') || relPath.startsWith('test/') || relPath === 'styles' || relPath === 'test') {
      continue;
    }
    if (!relPath.endsWith('.ts') && !relPath.endsWith('.tsx')) {
      continue;
    }
    if (relPath.endsWith('.test.ts') || relPath.endsWith('.test.tsx')) {
      continue;
    }
    const fullPath = join(srcDir, relPath);
    if (statSync(fullPath).isFile()) {
      targetFiles.push({
        relPath,
        content: readFileSync(fullPath, 'utf8'),
      });
    }
  }

  it('prohibits raw bg-indigo (use bg-indigo-solid for solid fills)', () => {
    const pattern = /\bbg-indigo\b(?!-)/;
    const offendingFiles = targetFiles
      .filter(({ content }) => pattern.test(content))
      .map(({ relPath }) => relPath);

    expect(
      offendingFiles,
      `Found raw bg-indigo in files (use bg-indigo-solid instead):\n${offendingFiles.join('\n')}`
    ).toEqual([]);
  });

  it('prohibits text-ochre (use text-ochre-ink for readable text)', () => {
    const pattern = /\btext-ochre\b(?!-)/;
    const offendingFiles = targetFiles
      .filter(({ content }) => pattern.test(content))
      .map(({ relPath }) => relPath);

    expect(
      offendingFiles,
      `Found text-ochre in files (use text-ochre-ink instead):\n${offendingFiles.join('\n')}`
    ).toEqual([]);
  });

  it('prohibits text-why, text-need-why and text-bad-why (they are background tints)', () => {
    const pattern = /\btext-(?:need-|bad-)?why\b/;
    const offendingFiles = targetFiles
      .filter(({ content }) => pattern.test(content))
      .map(({ relPath }) => relPath);

    expect(
      offendingFiles,
      `Found a why token used as text colour (use bg-why with text-ink):\n${offendingFiles.join('\n')}`
    ).toEqual([]);
  });

  it('prohibits hard-coded hex colors', () => {
    const pattern = /#[0-9a-fA-F]{6}\b/;
    const offendingFiles = targetFiles
      .filter(({ content }) => pattern.test(content))
      .map(({ relPath }) => relPath);

    expect(
      offendingFiles,
      `Found hard-coded hex colors in files:\n${offendingFiles.join('\n')}`
    ).toEqual([]);
  });
});
