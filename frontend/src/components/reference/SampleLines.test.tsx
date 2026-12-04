import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { LineOut } from '../../types'
import { markTerms } from './markTerms'
import { SampleLines } from './SampleLines'

const line = (id: number): LineOut => ({ id, source: `常連さん${id}`, translation: `Greeting ${id}` }) as unknown as LineOut
const page = (from: number, count: number, total: number) => ({ total, items: Array.from({ length: count }, (_, i) => line(from + i)) })

beforeEach(() => vi.restoreAllMocks())

function renderLines() {
  render(<MemoryRouter><SampleLines slug="s" term="常連さん" forms={['regular']} /></MemoryRouter>)
}

test('SampleLines shows 5, Show more appends 10 and goes away at the end', async () => {
  const get = vi.spyOn(api, 'getLines').mockResolvedValueOnce(page(1, 5, 12)).mockResolvedValueOnce(page(6, 7, 12))
  renderLines()
  expect(await screen.findByText('Greeting 5')).toBeInTheDocument()
  expect(get).toHaveBeenCalledWith('s', { source: '常連さん', limit: 5, offset: 0 })
  expect(screen.getAllByRole('link', { name: /Open line/ })).toHaveLength(5)
  await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
  expect(await screen.findByText('Greeting 12')).toBeInTheDocument()
  expect(get).toHaveBeenLastCalledWith('s', { source: '常連さん', limit: 10, offset: 5 })
  expect(screen.getAllByRole('link', { name: /Open line/ })).toHaveLength(12)
  expect(screen.queryByRole('button', { name: 'Show more' })).not.toBeInTheDocument()
})

test('with no line at all the section is left out', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue(page(1, 0, 0))
  const { container } = render(<MemoryRouter><SampleLines slug="s" term="常連さん" forms={[]} /></MemoryRouter>)
  await vi.waitFor(() => expect(api.getLines).toHaveBeenCalled())
  expect(screen.queryByText('Lines')).not.toBeInTheDocument()
  expect(container).toBeEmptyDOMElement()
})

test('markTerms bolds every form case-insensitively', () => {
  const { container } = render(<p>{markTerms('The Regular met a regular REGULAR', ['regular'])}</p>)
  expect([...container.querySelectorAll('b')].map((b) => b.textContent)).toEqual(['Regular', 'regular', 'REGULAR'])
  const { container: plain } = render(<p>{markTerms('nothing', [''])}</p>)
  expect(plain.querySelector('b')).toBeNull()
})
