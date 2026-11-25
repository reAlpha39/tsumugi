import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, test, vi } from 'vitest'
import { job } from '../../test/factories'
import type { JobFile, JobStage } from '../../types'
import { FILES_LEAD_PX, RunFiles } from './RunFiles'

const f = (path: string, processed: number, total: number): JobFile => ({ path, processed, total })
const run = (id: number, files: JobFile[]) => job({ id, files })
const list = () => screen.getByRole('region', { name: 'File list' })
const bar = (path: string) => screen.getByRole('progressbar', { name: path })

function layoutRows() {
  return vi.spyOn(HTMLElement.prototype, 'offsetTop', 'get').mockImplementation(function (this: HTMLElement) {
    if (!this.parentElement) return 0
    return Array.from(this.parentElement.children).indexOf(this) * 40
  })
}

function tenFiles(running: number): JobFile[] {
  return Array.from({ length: 10 }, (_, i) => {
    if (i < running) return f(`file_${i}.ks`, 10, 10)
    if (i === running) return f(`file_${i}.ks`, 4, 10)
    return f(`file_${i}.ks`, 0, 10)
  })
}

describe('RunFiles', () => {
  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  test('shows x of y and counts finished files', () => {
    render(<RunFiles job={job({ files: [f('a.ks', 10, 10), f('b.ks', 5, 20), f('c.ks', 0, 8)] })} />)

    const aCount = screen.getByText('10 of 10')
    expect(aCount).toHaveClass('text-moss')
    expect(aCount.closest('li')).toHaveAttribute('data-state', 'done')

    const bCount = screen.getByText('5 of 20')
    expect(bCount).toHaveClass('text-indigo')
    expect(bCount).toHaveClass('font-medium')
    expect(bCount.closest('li')).toHaveAttribute('data-state', 'running')

    const cCount = screen.getByText('0 of 8')
    expect(cCount).toHaveClass('text-muted')
    expect(cCount.closest('li')).toHaveAttribute('data-state', 'waiting')

    const doneCount = screen.getByText('1 of 3 done')
    expect(doneCount).toHaveClass('text-meta')
    expect(doneCount).toHaveClass('text-muted')
  })

  test('bars: moss when done, indigo while running, empty when waiting', () => {
    render(<RunFiles job={job({ files: [f('a.ks', 10, 10), f('b.ks', 5, 20), f('c.ks', 0, 8)] })} />)

    const barA = bar('a.ks')
    expect(barA.firstElementChild).toHaveClass('bg-moss')
    expect(barA.firstElementChild).toHaveStyle({ width: '100%' })

    const barB = bar('b.ks')
    expect(barB.firstElementChild).toHaveClass('bg-indigo-solid')
    expect(barB.firstElementChild).toHaveStyle({ width: '25%' })
    expect(barB).toHaveAttribute('aria-valuenow', '5')
    expect(barB).toHaveAttribute('aria-valuemax', '20')

    const barC = bar('c.ks')
    expect(barC.firstElementChild).toHaveStyle({ width: '0%' })
    expect(barC.firstElementChild).not.toHaveClass('bg-moss')
    expect(barC.firstElementChild).not.toHaveClass('bg-indigo-solid')
  })

  test('a file with more processed than total is done and never overflows', () => {
    render(<RunFiles job={job({ files: [f('o.ks', 12, 10)] })} />)

    expect(screen.getByText('1 of 1 done')).toBeInTheDocument()
    expect(bar('o.ks').firstElementChild).toHaveStyle({ width: '100%' })
    expect(bar('o.ks').firstElementChild).toHaveClass('bg-moss')
  })

  test('no job or no files says so and shows no count', () => {
    const { rerender } = render(<RunFiles job={null} />)
    expect(screen.getByText('No files yet.')).toBeInTheDocument()
    expect(screen.queryByText(/done$/)).not.toBeInTheDocument()
    expect(list()).toBeInTheDocument()

    rerender(<RunFiles job={job({ files: [] })} />)
    expect(screen.getByText('No files yet.')).toBeInTheDocument()
    expect(screen.queryByText(/done$/)).not.toBeInTheDocument()
    expect(list()).toBeInTheDocument()
  })

  test('opens with the running file FILES_LEAD_PX below the top', () => {
    layoutRows()

    const { unmount } = render(<RunFiles job={run(1, tenFiles(6))} />)
    expect(list().scrollTop).toBe(6 * 40 - FILES_LEAD_PX)
    unmount()

    const { unmount: unmount2 } = render(<RunFiles job={run(2, tenFiles(1))} />)
    expect(list().scrollTop).toBe(0)
    unmount2()

    render(<RunFiles job={run(3, tenFiles(10))} />)
    expect(list().scrollTop).toBe(0)
  })

  test('a progress update keeps where the owner scrolled, a new run places the list again', () => {
    layoutRows()

    const { rerender } = render(<RunFiles job={run(1, tenFiles(6))} />)
    expect(list().scrollTop).toBe(6 * 40 - FILES_LEAD_PX)

    list().scrollTop = 33

    rerender(<RunFiles job={run(1, tenFiles(7))} />)
    expect(list().scrollTop).toBe(33)

    rerender(<RunFiles job={run(2, tenFiles(8))} />)
    expect(list().scrollTop).toBe(8 * 40 - FILES_LEAD_PX)
  })

  test('names the stage the counts belong to while a stage is running', () => {
    const stages: JobStage[] = [
      { key: 'draft', label: 'Draft', state: 'done', done: 5, total: 5 },
      { key: 'review', label: 'Review', state: 'current', done: 1, total: 5 },
    ]
    render(<RunFiles job={job({ files: [f('a.ks', 2, 2), f('b.ks', 1, 3)], stages })} />)

    expect(screen.getByText('Review: 1 of 2 done')).toBeInTheDocument()
  })

  test('a file with no line in the stage says so, stays grey and is left out of the count', () => {
    render(<RunFiles job={job({ files: [f('a.ks', 0, 0), f('b.ks', 1, 3)] })} />)

    const none = screen.getByText('Nothing to do')
    expect(none).toHaveClass('text-muted')
    expect(none.closest('li')).toHaveAttribute('data-state', 'none')
    expect(bar('a.ks').firstElementChild).toHaveStyle({ width: '0%' })
    expect(bar('a.ks').firstElementChild).not.toHaveClass('bg-moss')
    expect(screen.queryByText('0 of 0')).toBeNull()
    expect(screen.getByText('0 of 1 done')).toBeInTheDocument()
  })

  test('a new stage places the list again at its first running file, past files with nothing to do', () => {
    layoutRows()
    const at = (key: 'draft' | 'review', state: 'current' | 'done'): JobStage => ({
      key, label: key, state, done: null, total: null,
    })
    const drafting = job({ id: 1, files: tenFiles(9), stages: [at('draft', 'current')] })
    const { rerender } = render(<RunFiles job={drafting} />)
    expect(list().scrollTop).toBe(9 * 40 - FILES_LEAD_PX)

    const reviewFiles = [f('file_0.ks', 0, 0), f('file_1.ks', 0, 0), f('file_2.ks', 0, 0), f('file_3.ks', 1, 4)]
    rerender(<RunFiles job={job({ id: 1, files: reviewFiles, stages: [at('draft', 'done'), at('review', 'current')] })} />)
    expect(list().scrollTop).toBe(3 * 40 - FILES_LEAD_PX)
  })
})
