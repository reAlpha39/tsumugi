import { act, renderHook } from '@testing-library/react'
import { useBaseline, useReportDirty } from './useDirty'

describe('useReportDirty', () => {
  test('reports false then true when dirty flips, and false on unmount', () => {
    const onDirtyChange = vi.fn()
    const { rerender, unmount } = renderHook(
      ({ dirty }) => useReportDirty(dirty, onDirtyChange),
      { initialProps: { dirty: false } },
    )
    expect(onDirtyChange).toHaveBeenCalledTimes(1)
    expect(onDirtyChange).toHaveBeenLastCalledWith(false)

    rerender({ dirty: true })
    expect(onDirtyChange).toHaveBeenCalledTimes(2)
    expect(onDirtyChange).toHaveBeenLastCalledWith(true)

    unmount()
    expect(onDirtyChange).toHaveBeenCalledTimes(3)
    expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  })

  test('does not call a missing callback', () => {
    const { rerender, unmount } = renderHook(
      ({ dirty }) => useReportDirty(dirty, undefined),
      { initialProps: { dirty: false } },
    )
    expect(() => {
      rerender({ dirty: true })
      unmount()
    }).not.toThrow()
  })
})

describe('useBaseline', () => {
  test('dirty follows draft against baseline', () => {
    const { result, rerender } = renderHook(
      ({ draft }) => useBaseline(draft),
      { initialProps: { draft: { chars: 46 } } },
    )
    expect(result.current.dirty).toBe(false)

    rerender({ draft: { chars: 48 } })
    expect(result.current.dirty).toBe(true)

    rerender({ draft: { chars: 46 } })
    expect(result.current.dirty).toBe(false)

    rerender({ draft: { chars: 48 } })
    expect(result.current.dirty).toBe(true)

    act(() => {
      result.current.markSaved({ chars: 48 })
    })
    expect(result.current.dirty).toBe(false)

    rerender({ draft: { chars: 50 } })
    expect(result.current.dirty).toBe(true)
    act(() => {
      result.current.markSaved({ chars: 48 })
    })
    expect(result.current.dirty).toBe(true)
  })
})
