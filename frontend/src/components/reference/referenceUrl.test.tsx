import { act, render, screen } from '@testing-library/react'
import { useEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router'
import { describe, expect, test } from 'vitest'
import { referencePath, referenceView, useReferenceUrl } from './referenceUrl'

let url!: ReturnType<typeof useReferenceUrl>

function Probe() {
  const hook = useReferenceUrl()
  useEffect(() => {
    url = hook
  })
  const { view, filter, item } = hook
  const { search } = useLocation()
  return (
    <p data-testid="probe">
      {view}|{filter ?? '-'}|{item ?? '-'}|{search}
    </p>
  )
}

const renderAt = (entry: string) =>
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Probe />
    </MemoryRouter>,
  )

describe('useReferenceUrl', () => {
  test('view, filter and item read from the URL; home and all are the defaults', () => {
    renderAt('/p/s/reference?tab=characters&filter=waiting&item=e12')
    expect(screen.getByTestId('probe')).toHaveTextContent('characters|waiting|e12|')

    renderAt('/p/s/reference')
    expect(screen.getAllByTestId('probe')[1]).toHaveTextContent('home|-|-|')

    renderAt('/p/s/reference?filter=all')
    expect(screen.getAllByTestId('probe')[2]).toHaveTextContent('glossary|-|-|')
  })

  test('setTab clears filter and item; setFilter clears item; an unknown tab reads as home', () => {
    renderAt('/p/s/reference?tab=nope&filter=waiting&item=p3')
    expect(screen.getByTestId('probe')).toHaveTextContent('home|waiting|p3|')

    act(() => url.setFilter('flexible'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|flexible|-|?filter=flexible')

    act(() => url.setItem('e12'))
    expect(screen.getByTestId('probe')).toHaveTextContent('?tab=glossary&filter=flexible&item=e12')

    act(() => url.setFilter('all'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|?tab=glossary')

    act(() => url.setTab('style-guide'))
    expect(screen.getByTestId('probe')).toHaveTextContent('style-guide|-|-|?tab=style-guide')

    act(() => url.setTab('glossary'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|?tab=glossary')
  })

  test('two updates in one event both land', () => {
    renderAt('/p/s/reference')
    act(() => {
      url.setFilter('waiting')
      url.setItem('e1')
    })
    expect(screen.getByTestId('probe')).toHaveTextContent('waiting|e1')
  })

  test('setTab and then setItem in one event keep the page', () => {
    renderAt('/p/s/reference')
    act(() => {
      url.setTab('glossary')
      url.setItem('e1')
    })
    expect(screen.getByTestId('probe')).toHaveTextContent('?tab=glossary&item=e1')
  })

  test('an old item link stays on Glossary when the entry is closed or the filter cleared', () => {
    renderAt('/p/s/reference?item=e5')
    act(() => url.setItem(null))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|?tab=glossary')
    act(() => url.setFilter('all'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|?tab=glossary')
  })
})

test.each([
  ['', 'home'], ['tab=glossary', 'glossary'], ['tab=routes', 'routes'], ['tab=nope', 'home'], ['tab=nope&item=e5', 'home'],
  ['item=e5', 'glossary'], ['filter=waiting', 'glossary'], ['tab=audit&item=a1', 'audit'],
])('?%s opens %s', (search, view) => expect(referenceView(new URLSearchParams(search))).toBe(view))

test('referencePath names the page', () => {
  expect(referencePath('s', 'home')).toBe('/p/s/reference')
  expect(referencePath('s', 'style-guide')).toBe('/p/s/reference?tab=style-guide')
})

test('referencePath names an item so that useReferenceUrl reads it back whole', () => {
  expect(referencePath('s', 'glossary', 'p3')).toBe('/p/s/reference?tab=glossary&item=p3')
  expect(referencePath('s', 'glossary', null)).toBe('/p/s/reference?tab=glossary')
  renderAt(referencePath('s', 'characters', 'tA&B #1 店主'))
  expect(url).toMatchObject({ view: 'characters', item: 'tA&B #1 店主' })
})
