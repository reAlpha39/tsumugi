import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { referenceState } from '../../test/factories'
import type { ReferenceInUse } from '../../types'
import { InUseCard } from './InUseCard'

const none = referenceState().in_use
const card = (inUse: ReferenceInUse | null) =>
  render(
    <MemoryRouter>
      <InUseCard slug="s" inUse={inUse} />
    </MemoryRouter>,
  )
const rows = (over: Partial<ReferenceInUse>) => {
  const { container, unmount } = card({ ...none, ...over })
  const out = [...container.querySelectorAll('dt')].map((dt) => [dt.textContent, dt.nextElementSibling!.textContent])
  unmount()
  return out
}

test('what is in use, in four rows', () => {
  expect(rows({ glossary: 86, characters: 9, auto_named: 2, style_guide_chars: 8926, style_guide_max: 10500, routes: 4, route_scripts: 49 })).toEqual([
    ['Glossary', '86 entries'],
    ['Characters', '9, 2 named automatically'],
    ['Style guide', '8,926 of 10,500 characters'],
    ['Routes', '4 routes, 49 scripts'],
  ])
})

test('single and missing things', () => {
  expect(rows({ glossary: 1, characters: 9, routes: 1, route_scripts: 1 }).map(([, v]) => v)).toEqual(['1 entry', '9', 'Not set', '1 route, 1 script'])
  expect(rows({}).map(([, v]) => v)).toEqual(['0 entries', '0', 'Not set', 'None'])
})

test('has its title while the state loads', () => {
  const { container } = card(null)
  expect(container.querySelector('.shown-late')).not.toBeNull()
  expect(screen.getByRole('heading', { name: 'In use now' })).toBeInTheDocument()
})

test('each label is a link to its page', () => {
  card(none)
  expect(screen.getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])).toEqual([
    ['Glossary', '/p/s/reference?tab=glossary'],
    ['Characters', '/p/s/reference?tab=characters'],
    ['Style guide', '/p/s/reference?tab=style-guide'],
    ['Routes', '/p/s/reference?tab=routes'],
  ])
})
