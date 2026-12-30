// @vitest-environment node
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

export const EXPECTED_VARIABLES = [
  '--paper',
  '--surface',
  '--input',
  '--ink',
  '--muted',
  '--rule',
  '--field',
  '--indigo',
  '--indigo-solid',
  '--indigo-tint',
  '--indigo-line',
  '--moss',
  '--moss-ink',
  '--moss-tint',
  '--ochre',
  '--ochre-ink',
  '--ochre-tint',
  '--crimson',
  '--crimson-tint',
  '--danger-line',
  '--why',
  '--need-bg',
  '--need-line',
  '--need-why',
  '--bad-bg',
  '--bad-line',
  '--bad-why',
  '--textbox',
  '--textbox-ink',
  '--textbox-line',
  '--step',
  '--del-strong',
  '--add-strong',
];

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
  themeInlineBlock: string;
  themeBlock: string;
  darkBlock: string;
} {
  const lightMatch = css.match(/:root\s*(?!\[)\{([^}]+)\}/);
  const darkMatch = css.match(/:root\[data-theme=['"]dark['"]\]\s*\{([^}]+)\}/);
  const themeInlineMatch = css.match(/@theme\s+inline\s*\{([^}]+)\}/);
  const themeMatch = css.match(/@theme\s*(?!inline)\{([^}]+)\}/);

  return {
    lightVars: lightMatch ? parseCssVariables(lightMatch[1]) : {},
    darkVars: darkMatch ? parseCssVariables(darkMatch[1]) : {},
    themeInlineBlock: themeInlineMatch ? themeInlineMatch[1] : '',
    themeBlock: themeMatch ? themeMatch[1] : '',
    darkBlock: darkMatch ? darkMatch[1] : '',
  };
}

/** WCAG contrast of two `#rrggbb` colours. */
function contrast(a: string, b: string): number {
  const luminance = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((at) => {
      const c = parseInt(hex.slice(at, at + 2), 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const [dark, light] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (light + 0.05) / (dark + 0.05);
}

describe('tokens.css', () => {
  const tokensCss = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8');
  const { lightVars, darkVars, themeInlineBlock, themeBlock, darkBlock } = parseCssBlocks(tokensCss);

  it('defines the same variables in the light and the dark set', () => {
    const lightKeys = Object.keys(lightVars).sort();
    const darkKeys = Object.keys(darkVars).sort();
    const expected = [...EXPECTED_VARIABLES].sort();

    expect(lightKeys).toEqual(expected);
    expect(darkKeys).toEqual(expected);
    expect(lightKeys).toEqual(darkKeys);
  });

  it('maps every colour variable to a Tailwind colour', () => {
    for (const varName of EXPECTED_VARIABLES) {
      const colorName = varName.replace(/^--/, '');
      const expectedLine = `--color-${colorName}: var(${varName});`;
      expect(themeInlineBlock).toContain(expectedLine);
    }
  });

  it.each([['light', lightVars], ['dark', darkVars]])('a field border and its hover stand out 3 to 1 on every ground a field sits on in %s', (_theme, vars) => {
    for (const border of ['--field', '--muted']) {
      for (const ground of ['--paper', '--surface', '--input', '--indigo-tint']) {
        expect(contrast(vars[border], vars[ground]), `${border} on ${ground}`).toBeGreaterThanOrEqual(3);
      }
    }
  });

  it('has the radii and the page title size', () => {
    expect(themeBlock).toContain('--radius-control: 6px;');
    expect(themeBlock).toContain('--radius-card: 10px;');
    expect(themeBlock).toContain('--radius-window: 8px;');
    expect(themeBlock).toContain('--text-page: 22px;');
  });

  it('declares the dark colour scheme', () => {
    expect(darkBlock).toContain('color-scheme: dark');
  });
});
