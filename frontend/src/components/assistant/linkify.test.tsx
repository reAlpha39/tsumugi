import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { linkify } from './linkify'

const view = (text: string) => render(<MemoryRouter><p>{linkify(text, 'dc5')}</p></MemoryRouter>).container

test('#3366 links to /p/dc5/lines?line=3366', () => {
  const link = view('see #3366 now').querySelector('a')
  expect(link?.getAttribute('href')).toBe('/p/dc5/lines?line=3366')
})

test('a /p/dc5/logs path and a [run](/p/dc5/run) link become router links', () => {
  const links = [...view('open /p/dc5/logs, or [run](/p/dc5/run).').querySelectorAll('a')]
  expect(links.map((a) => [a.getAttribute('href'), a.textContent])).toEqual([['/p/dc5/logs', '/p/dc5/logs'], ['/p/dc5/run', 'run']])
})

test('linkify keeps foreign and external links as text', () => {
  const box = view('/p/other/lines [x](https://evil.example) javascript:alert(1) <img src=x> [y](/p/dc5/../x) /p/dc5/%2e%2e/other/lines [z](/p/dc5/%2E%2E/other) /p/dc5/.%2e/x /p/dc5/..\\other [w](/p/dc5/..\\o)')
  expect(box.querySelector('a')).toBeNull()
  expect(box.querySelector('img')).toBeNull()
  expect(box.textContent).toContain('/p/other/lines')
  expect(box.textContent).toContain('x (https://evil.example)')
  expect(box.textContent).toContain('javascript:alert(1)')
  expect(box.textContent).toContain('<img src=x>')
  expect(box.textContent).toContain('/p/dc5/%2e%2e/other/lines')
  expect(box.textContent).toContain('/p/dc5/..\\other')
})

test('#1234567890123456 (16 digits) stays text', () => {
  const box = view('#1234567890123456')
  expect(box.querySelector('a')).toBeNull()
  expect(box.textContent).toBe('#1234567890123456')
})
