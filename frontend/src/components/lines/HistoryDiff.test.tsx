import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { diffRows } from './diffRows'
import { HistoryDiff } from './HistoryDiff'

describe('HistoryDiff', () => {
  it('a changed row pair', () => {
    const diff = diffRows('Get back!', 'Get out!')
    const { container, getByRole } = render(<HistoryDiff diff={diff} />)
    const group = getByRole('group', { name: 'Changes' })
    expect(group).toBeInTheDocument()

    const rows = container.querySelectorAll<HTMLElement>('[data-kind]')
    expect(rows).toHaveLength(2)

    const [delRow, addRow] = Array.from(rows)
    expect(delRow.getAttribute('data-kind')).toBe('del')
    expect(delRow).toHaveClass('bg-crimson-tint')
    const delGutter = delRow.firstElementChild as HTMLElement
    expect(delGutter.textContent).toBe('−')
    expect(delGutter).toHaveClass('text-crimson')
    const delMark = delRow.querySelector('mark')
    expect(delMark).toBeInTheDocument()
    expect(delMark?.textContent).toBe('back!')
    expect(delMark).toHaveClass('bg-del-strong')
    const delTextCell = delRow.lastElementChild as HTMLElement
    expect(delTextCell.textContent).toBe('Get back!')

    expect(addRow.getAttribute('data-kind')).toBe('add')
    expect(addRow).toHaveClass('bg-moss-tint')
    const addGutter = addRow.firstElementChild as HTMLElement
    expect(addGutter.textContent).toBe('+')
    expect(addGutter).toHaveClass('text-moss-ink')
    const addMark = addRow.querySelector('mark')
    expect(addMark).toBeInTheDocument()
    expect(addMark?.textContent).toBe('out!')
    expect(addMark).toHaveClass('bg-add-strong')
  })

  it('an unchanged row is muted context with an empty gutter', () => {
    const diff = diffRows('One\nTwo\nThree', 'One\nTwo more\nThree')
    const { container } = render(<HistoryDiff diff={diff} />)
    const rows = Array.from(container.querySelectorAll<HTMLElement>('[data-kind]'))
    expect(rows.map((r) => r.getAttribute('data-kind'))).toEqual(['same', 'del', 'add', 'same'])

    const sameRows = rows.filter((r) => r.getAttribute('data-kind') === 'same')
    expect(sameRows).toHaveLength(2)
    for (const row of sameRows) {
      expect(row).toHaveClass('text-muted')
      expect(row).not.toHaveClass('bg-moss-tint')
      expect(row).not.toHaveClass('bg-crimson-tint')
      const gutter = row.firstElementChild as HTMLElement
      expect(gutter.textContent).toBe('')
      expect(row.querySelector('mark')).toBeNull()
    }
  })

  it('rows without a partner have no highlight', () => {
    const diff1 = diffRows(null, 'Hi')
    const { container: c1 } = render(<HistoryDiff diff={diff1} />)
    const hiRow = c1.querySelector<HTMLElement>('[data-kind]')
    expect(hiRow?.querySelector('mark')).toBeNull()

    const diff2 = diffRows('One', 'One\nTwo')
    const { container: c2 } = render(<HistoryDiff diff={diff2} />)
    const rows2 = Array.from(c2.querySelectorAll<HTMLElement>('[data-kind]'))
    const twoRow = rows2.find((r) => r.textContent?.includes('Two'))
    expect(twoRow?.querySelector('mark')).toBeNull()
  })

  it('placeholders stay whole', () => {
    const diff = diffRows('[[T0]]a', '[[T1]]a')
    const { container } = render(<HistoryDiff diff={diff} />)
    const rows = Array.from(container.querySelectorAll<HTMLElement>('[data-kind]'))
    const [delRow, addRow] = rows

    const delMark = delRow.querySelector('mark')
    expect(delMark?.textContent).toBe('[[T0]]')
    const delChip = delMark?.querySelector('.font-mono')
    expect(delChip).toBeInTheDocument()
    expect(delChip?.textContent).toBe('[[T0]]')

    const addMark = addRow.querySelector('mark')
    expect(addMark?.textContent).toBe('[[T1]]')
    const addChip = addMark?.querySelector('.font-mono')
    expect(addChip).toBeInTheDocument()
    expect(addChip?.textContent).toBe('[[T1]]')

    expect(delRow.lastElementChild?.textContent).toBe('[[T0]]a')
    expect(addRow.lastElementChild?.textContent).toBe('[[T1]]a')
  })

  it('an empty row keeps its height', () => {
    const diff = diffRows(null, 'a\n\nb')
    const { container } = render(<HistoryDiff diff={diff} />)
    const rows = Array.from(container.querySelectorAll<HTMLElement>('[data-kind]'))
    expect(rows).toHaveLength(3)
    const middleRow = rows[1]
    const textCell = middleRow.lastElementChild as HTMLElement
    expect(textCell).toHaveClass('min-h-5')
  })

  it('a long unbroken row wraps', () => {
    const diff = diffRows('short', 'a'.repeat(200))
    const { container } = render(<HistoryDiff diff={diff} />)
    const rows = Array.from(container.querySelectorAll<HTMLElement>('[data-kind]'))
    for (const row of rows) {
      const textCell = row.lastElementChild as HTMLElement
      expect(textCell).toHaveClass('whitespace-pre-wrap')
      expect(textCell).toHaveClass('break-words')
      expect(textCell).toHaveClass('min-w-0')
    }
  })

  it('no strike-through, no underline', () => {
    const diff = diffRows('old text', 'new text')
    const { container } = render(<HistoryDiff diff={diff} />)
    expect(container.querySelector('del')).toBeNull()
    expect(container.querySelector('ins')).toBeNull()
    expect(container.innerHTML).not.toContain('line-through')
    expect(container.innerHTML).not.toContain('underline')
  })

  it('the block is bordered and rounded', () => {
    const diff = diffRows('a', 'b')
    const { getByRole } = render(<HistoryDiff diff={diff} />)
    const group = getByRole('group', { name: 'Changes' })
    expect(group).toHaveClass('rounded-window')
    expect(group).toHaveClass('border')
    expect(group).toHaveClass('border-rule')
    expect(group).toHaveClass('overflow-hidden')
    expect(group).toHaveClass('text-body')
    expect(group).toHaveClass('mt-2')
  })
})
