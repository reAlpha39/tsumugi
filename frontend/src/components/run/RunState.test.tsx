import { act, render, screen } from '@testing-library/react'
import { TriangleAlert } from 'lucide-react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { localIso } from '../../test/clock'
import { LiveTime, StatePill } from './RunState'

describe('StatePill', () => {
  test('shows the word with a filled dot, a hollow one, or the icon', () => {
    const { rerender } = render(<StatePill look={{ word: 'Running', tone: 'indigo' }} />)
    const mark = () => screen.getByText(/Running/).firstElementChild!
    expect(mark().getAttribute('class')).toContain('bg-current')
    rerender(<StatePill look={{ word: 'Running', tone: 'neutral', hollow: true }} />)
    expect(mark().getAttribute('class')).toContain('border-current')
    rerender(<StatePill look={{ word: 'Running', tone: 'ochre', Icon: TriangleAlert }} />)
    expect(mark().tagName).toBe('svg')
  })
})

describe('LiveTime', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 9, 26, 14, 6, 32))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  test('ticks each second while the run has not ended', () => {
    render(<LiveTime begun={localIso(9, 26, 14, 5)} />)
    expect(screen.getByText('1 min 32 s, started 14:05')).toBeTruthy()
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(screen.getByText('1 min 33 s, started 14:05')).toBeTruthy()
  })

  test('stands still once the run has ended', () => {
    render(<LiveTime begun={localIso(9, 26, 14, 5)} ended={localIso(9, 26, 14, 6)} className="text-muted" />)
    act(() => {
      vi.advanceTimersByTime(5000)
    })
    expect(screen.getByText('1 min 0 s, started 14:05').className).toBe('text-muted')
  })
})
