// @vitest-environment node
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

export function parseCssVariables(blockContent: string): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const line of blockContent.split('\n')) {
    const trimmed = line.trim();
    const match = trimmed.match(/^(--[a-z0-9-]+)\s*:\s*([^;]+);/);
    if (match) {
      vars[match[1]] = match[2].trim();
    }
  }
  return vars;
}

export function parseCssBlocks(css: string): {
  lightVars: Record<string, string>;
  darkVars: Record<string, string>;
} {
  const lightMatch = css.match(/:root\s*(?!\[)\{([^}]+)\}/);
  const darkMatch = css.match(/:root\[data-theme=['"]dark['"]\]\s*\{([^}]+)\}/);

  return {
    lightVars: lightMatch ? parseCssVariables(lightMatch[1]) : {},
    darkVars: darkMatch ? parseCssVariables(darkMatch[1]) : {},
  };
}

export function relativeLuminance(hex: string): number {
  const cleanHex = hex.replace('#', '');
  const r = parseInt(cleanHex.slice(0, 2), 16) / 255;
  const g = parseInt(cleanHex.slice(2, 4), 16) / 255;
  const b = parseInt(cleanHex.slice(4, 6), 16) / 255;

  const toLin = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  return 0.2126 * toLin(r) + 0.7152 * toLin(g) + 0.0722 * toLin(b);
}

export function contrast(a: string, b: string): number {
  const l1 = relativeLuminance(a);
  const l2 = relativeLuminance(b);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

const CONTRAST_PAIRS: [string, string][] = [
  ['ink', 'paper'],
  ['ink', 'surface'],
  ['ink', 'crimson-tint'],
  ['ink', 'moss-tint'],
  ['ink', 'del-strong'],
  ['ink', 'add-strong'],
  ['ink', 'why'],
  ['ink', 'need-why'],
  ['ink', 'bad-why'],
  ['muted', 'surface'],
  ['muted', 'paper'],
  ['muted', 'input'],
  ['muted', 'indigo-tint'],
  ['muted', 'need-bg'],
  ['muted', 'need-why'],
  ['muted', 'bad-bg'],
  ['muted', 'bad-why'],
  ['muted', 'why'],
  ['indigo', 'indigo-tint'],
  ['indigo', 'surface'],
  ['indigo', 'paper'],
  ['moss', 'surface'],
  ['moss-ink', 'moss-tint'],
  ['ochre-ink', 'ochre-tint'],
  ['ochre-ink', 'surface'],
  ['ochre-ink', 'paper'],
  ['ochre-ink', 'need-bg'],
  ['crimson', 'crimson-tint'],
  ['crimson', 'surface'],
  ['crimson', 'paper'],
  ['crimson', 'bad-bg'],
  ['textbox-ink', 'textbox'],
];

describe('contrast ratios', () => {
  const tokensCss = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8');
  const { lightVars, darkVars } = parseCssBlocks(tokensCss);

  it('verifies contrast helper can fail on low contrast', () => {
    expect(contrast('#777777', '#ffffff')).toBeLessThan(4.5);
  });

  describe('light theme contrast', () => {
    for (const [fg, bg] of CONTRAST_PAIRS) {
      it(`has >= 4.5 contrast for ${fg}/${bg}`, () => {
        const fgColor = lightVars[`--${fg}`];
        const bgColor = lightVars[`--${bg}`];
        expect(fgColor).toBeDefined();
        expect(bgColor).toBeDefined();
        const ratio = contrast(fgColor, bgColor);
        expect(ratio, `contrast ratio for ${fg}/${bg} (${fgColor} on ${bgColor})`).toBeGreaterThanOrEqual(4.5);
      });
    }

    it('has >= 4.5 contrast for #ffffff on indigo-solid', () => {
      const bgColor = lightVars['--indigo-solid'];
      expect(bgColor).toBeDefined();
      const ratio = contrast('#ffffff', bgColor);
      expect(ratio, `contrast ratio for #ffffff on ${bgColor}`).toBeGreaterThanOrEqual(4.5);
    });
  });

  describe('dark theme contrast', () => {
    for (const [fg, bg] of CONTRAST_PAIRS) {
      it(`has >= 4.5 contrast for ${fg}/${bg}`, () => {
        const fgColor = darkVars[`--${fg}`];
        const bgColor = darkVars[`--${bg}`];
        expect(fgColor).toBeDefined();
        expect(bgColor).toBeDefined();
        const ratio = contrast(fgColor, bgColor);
        expect(ratio, `contrast ratio for ${fg}/${bg} (${fgColor} on ${bgColor})`).toBeGreaterThanOrEqual(4.5);
      });
    }

    it('has >= 4.5 contrast for #ffffff on indigo-solid', () => {
      const bgColor = darkVars['--indigo-solid'];
      expect(bgColor).toBeDefined();
      const ratio = contrast('#ffffff', bgColor);
      expect(ratio, `contrast ratio for #ffffff on ${bgColor}`).toBeGreaterThanOrEqual(4.5);
    });
  });
});
