import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { line } from '../../test/factories'
import type { LineContext } from '../../types'
import { ContextGrid } from './ContextGrid'

describe('ContextGrid', () => {
  const beforeLines: LineContext[] = [
    { id: 1, speaker_raw: 'Spk1', source: 'Japanese 1', translation: 'English 1' },
    { id: 2, speaker_raw: 'Spk2', source: 'Japanese 2 with [[T0]]', translation: 'English 2' },
  ]
  const currentLine = line(3, {
    speaker_raw: 'Spk3',
    source: 'Japanese 3',
    translation: 'English 3',
  })
  const afterLines: LineContext[] = [
    { id: 4, speaker_raw: null, source: 'Japanese 4', translation: null },
  ]

  it('shows two lines before, the current and one after in order, each with Japanese and English', () => {
    render(<ContextGrid before={beforeLines} line={currentLine} after={afterLines} />)

    const group = screen.getByRole('group', { name: 'Context' })
    expect(group).toBeInTheDocument()

    // Find all rows inside the group
    const rows = group.children
    expect(rows).toHaveLength(4)

    expect(within(rows[0] as HTMLElement).getByText('Japanese 1')).toBeInTheDocument()
    expect(within(rows[0] as HTMLElement).getByText('English 1')).toBeInTheDocument()
    expect(within(rows[0] as HTMLElement).getByText('Spk1')).toBeInTheDocument()

    expect(within(rows[1] as HTMLElement).getByText(/Japanese 2 with/)).toBeInTheDocument()
    expect(within(rows[1] as HTMLElement).getByText('English 2')).toBeInTheDocument()

    expect(within(rows[2] as HTMLElement).getByText('Japanese 3')).toBeInTheDocument()
    expect(within(rows[2] as HTMLElement).getByText('English 3')).toBeInTheDocument()

    expect(within(rows[3] as HTMLElement).getByText('Japanese 4')).toBeInTheDocument()
  })

  it('marks only the current row with aria-current="true", bg-indigo-tint and border-l-indigo-solid', () => {
    render(<ContextGrid before={beforeLines} line={currentLine} after={afterLines} />)

    const group = screen.getByRole('group', { name: 'Context' })
    const rows = Array.from(group.children) as HTMLElement[]

    expect(rows[2]).toHaveAttribute('aria-current', 'true')
    expect(rows[2].className).toContain('bg-indigo-tint')
    expect(rows[2].className).toContain('border-l-indigo-solid')

    for (const other of [rows[0], rows[1], rows[3]]) {
      expect(other).not.toHaveAttribute('aria-current')
      expect(other.className).not.toContain('bg-indigo-tint')
      expect(other.className).toContain('border-l-transparent')
    }
  })

  it('stacks every context row in a narrow container', () => {
    render(<ContextGrid before={beforeLines} line={currentLine} after={afterLines} />)
    for (const row of Array.from(screen.getByRole('group', { name: 'Context' }).children)) {
      expect(row).toHaveClass('grid-cols-[64px_1fr_1fr]', '@max-[520px]:grid-cols-1')
    }
  })

  it('wraps speaker labels without truncation', () => {
    render(<ContextGrid before={beforeLines} line={currentLine} after={afterLines} />)
    const speaker = screen.getByText('Spk3')
    expect(speaker).toHaveClass('wrap-anywhere')
    expect(speaker).not.toHaveClass('truncate')
  })

  it('renders [[T0]] in a source as a font-mono chip', () => {
    render(<ContextGrid before={beforeLines} line={currentLine} after={afterLines} />)

    const chip = screen.getByText('[[T0]]')
    expect(chip).toBeInTheDocument()
    expect(chip).toHaveClass('font-mono')
  })

  it('renders an empty English cell without "Not translated yet" for a line without translation', () => {
    render(<ContextGrid before={beforeLines} line={currentLine} after={afterLines} />)

    const group = screen.getByRole('group', { name: 'Context' })
    const rows = group.children
    const row4 = rows[3] as HTMLElement

    expect(within(row4).queryByText('Not translated yet')).not.toBeInTheDocument()
    expect(screen.queryByText('Not translated yet')).not.toBeInTheDocument()
  })
})
