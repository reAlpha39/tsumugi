import { act, renderHook } from '@testing-library/react'
import { MemoryRouter, useLocation, useNavigate } from 'react-router'
import { describe, expect, it } from 'vitest'
import { useScriptsUrl } from './useScriptsUrl'

describe('useScriptsUrl', () => {
  it('reads and updates URL state while preserving other parameters', () => {
    const { result } = renderHook(() => ({ url: useScriptsUrl(), location: useLocation() }), {
      wrapper: ({ children }) => <MemoryRouter initialEntries={['/?file=3&q=当主&line=42&other=kept']}>{children}</MemoryRouter>,
    })
    expect(result.current.url).toMatchObject({ fileId: 3, q: '当主', lineId: 42 })
    act(() => result.current.url.setQuery(''))
    expect(result.current.url).toMatchObject({ fileId: 3, q: '', lineId: null })
    expect(new URLSearchParams(result.current.location.search).get('other')).toBe('kept')
    act(() => result.current.url.setLine(9359))
    expect(result.current.url.lineId).toBe(9359)
    act(() => result.current.url.setFile(null))
    expect(result.current.url.fileId).toBeNull()
    act(() => result.current.url.setLine(null))
    expect(new URLSearchParams(result.current.location.search).has('line')).toBe(false)
  })
  it('combines setters in one event and follows external navigation', () => {
    const { result } = renderHook(() => ({ url: useScriptsUrl(), navigate: useNavigate() }), {
      wrapper: ({ children }) => <MemoryRouter initialEntries={['/?file=7', '/?q=foo&line=42'] } initialIndex={1}>{children}</MemoryRouter>,
    })
    act(() => {
      result.current.url.setQuery('')
      result.current.url.setFile(3)
    })
    expect(result.current.url).toMatchObject({ fileId: 3, q: '', lineId: null })
    act(() => result.current.navigate(-2))
    expect(result.current.url).toMatchObject({ fileId: 7, q: '', lineId: null })
    act(() => result.current.url.setLine(9))
    expect(result.current.url).toMatchObject({ fileId: 7, q: '', lineId: 9 })
  })
  it('ignores invalid IDs and preserves existing line-only links', () => {
    const { result } = renderHook(() => useScriptsUrl(), {
      wrapper: ({ children }) => <MemoryRouter initialEntries={['/?file=nope&line=9359']}>{children}</MemoryRouter>,
    })
    expect(result.current).toMatchObject({ fileId: null, lineId: 9359 })
  })
})
