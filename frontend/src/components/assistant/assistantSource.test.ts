// @vitest-environment node
import { expect, test } from 'vitest'
import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'

const dir = fileURLToPath(new URL('.', import.meta.url))
const sources = readdirSync(dir)
  .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f))
  .map((f) => ({ f, text: readFileSync(join(dir, f), 'utf8') }))

test('no Sparkles or Bot icon and no shadow, gradient or all-caps class in the assistant files', () => {
  expect(sources.length).toBeGreaterThan(5)
  const found = sources.filter(({ text }) => /\b(Sparkles|Bot|Wand\w*)\b|shadow|uppercase|gradient/.test(text)).map(({ f }) => f)
  expect(found).toEqual([])
})
