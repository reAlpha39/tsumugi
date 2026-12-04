import { act, render, screen } from '@testing-library/react'
import { useEffect } from 'react'
import { MemoryRouter, useLocation } from 'react-router'
import { describe, expect, test } from 'vitest'
import { useReferenceUrl } from './referenceUrl'

let url!: ReturnType<typeof useReferenceUrl>

function Probe() {
  const hook = useReferenceUrl()
  useEffect(() => {
    url = hook
  })
  const { tab, filter, item } = hook
  const { search } = useLocation()
  return (
    <p data-testid="probe">
      {tab}|{filter ?? '-'}|{item ?? '-'}|{search}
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
  test('tab, filter and item read from the URL; glossary and all are the defaults', () => {
    renderAt('/p/s/reference?tab=characters&filter=waiting&item=e12')
    expect(screen.getByTestId('probe')).toHaveTextContent('characters|waiting|e12|')

    renderAt('/p/s/reference')
    expect(screen.getAllByTestId('probe')[1]).toHaveTextContent('glossary|-|-|')

    renderAt('/p/s/reference?filter=all')
    expect(screen.getAllByTestId('probe')[2]).toHaveTextContent('glossary|-|-|')
  })

  test('setTab clears filter and item; setFilter clears item; an unknown tab reads as glossary', () => {
    renderAt('/p/s/reference?tab=nope&filter=waiting&item=p3')
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|waiting|p3|')

    act(() => url.setFilter('flexible'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|flexible|-|?filter=flexible')

    act(() => url.setItem('e12'))
    expect(screen.getByTestId('probe')).toHaveTextContent('?filter=flexible&item=e12')

    act(() => url.setFilter('all'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|')

    act(() => url.setTab('style-guide'))
    expect(screen.getByTestId('probe')).toHaveTextContent('style-guide|-|-|?tab=style-guide')

    act(() => url.setTab('glossary'))
    expect(screen.getByTestId('probe')).toHaveTextContent('glossary|-|-|')
  })

  test('two updates in one event both land', () => {
    renderAt('/p/s/reference')
    act(() => {
      url.setFilter('waiting')
      url.setItem('e1')
    })
    expect(screen.getByTestId('probe')).toHaveTextContent('waiting|e1')
  })
})
