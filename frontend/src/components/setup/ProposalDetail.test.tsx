import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { characterProposal, proposal, styleGuideProposal } from '../../test/factories'
import { ProposalDetail } from './ProposalDetail'

describe('ProposalDetail', () => {
  it('ProposalDetail shows the why, the evidence and the highlighted term', () => {
    const item = proposal(1, {
      key: '秤事',
      note: 'Recurring term across several chapters.',
      payload: {
        english: 'Hakarigoto',
        category: 'concept',
        entry_note: 'A special concept.',
        marker: 'drift',
        evidence: { form_lines: 11, term_lines: 37 },
        sample_line_ids: [1],
      },
      samples: [
        {
          line_id: 1,
          file_path: 'scenario/first.ks',
          ordinal: 10,
          source: 'これは秤事の儀式だ',
          translation: 'This is the ceremony of Hakarigoto.',
        },
      ],
    })

    const { container } = render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    // Region named "Proposal detail"
    expect(screen.getByRole('region', { name: 'Proposal detail' })).toBeInTheDocument()

    // Why box (the note)
    expect(screen.getByText('Recurring term across several chapters.')).toBeInTheDocument()

    // Evidence line
    expect(screen.getByText('Hakarigoto in 11 of 37 lines')).toBeInTheDocument()

    // Term highlighted in <mark>
    expect(container.querySelector('mark')?.textContent).toBe('秤事')

    // Translation beneath
    expect(screen.getByText('This is the ceremony of Hakarigoto.')).toBeInTheDocument()

    // Term lines count & marker pill
    expect(screen.getByText('37 lines')).toBeInTheDocument()
    expect(screen.getByText('Drift')).toBeInTheDocument()
  })

  it('ProposalDetail accepts with the owner edits', async () => {
    const item = proposal(1, {
      key: '秤事',
      payload: {
        english: 'Hakarigoto',
        category: 'concept',
        entry_note: 'Old note',
        marker: '',
        evidence: { form_lines: 1, term_lines: 1 },
        sample_line_ids: [1],
      },
    })
    const onAccept = vi.fn()

    render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    const englishInput = screen.getByLabelText('English')
    const categorySelect = screen.getByLabelText('Category')
    const noteInput = screen.getByLabelText('Note')

    await userEvent.clear(englishInput)
    await userEvent.type(englishInput, 'Hyouji')
    await userEvent.selectOptions(categorySelect, 'concept')
    await userEvent.clear(noteInput)
    await userEvent.type(noteInput, 'Custom note')

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))

    expect(onAccept).toHaveBeenCalledWith(1, {
      english: 'Hyouji',
      category: 'concept',
      entry_note: 'Custom note',
    })
  })

  it('glossary proposal kind is editable and included in the accepted edit', async () => {
    const item = proposal(1, { payload: {
      english: 'Hakarigoto', category: 'concept', entry_note: '', marker: '', kind: 'fixed',
      evidence: { form_lines: 1, term_lines: 1 }, sample_line_ids: [1],
    } })
    const onAccept = vi.fn()
    render(<ProposalDetail item={item} busy={false} error={null} onAccept={onAccept} onReject={vi.fn()} onRestore={vi.fn()} onRollback={vi.fn()} />)
    await userEvent.selectOptions(screen.getByLabelText('Glossary kind'), 'flexible')
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(onAccept).toHaveBeenCalledWith(1, expect.objectContaining({ kind: 'flexible' }))
  })

  it('a glossary proposal from before kinds existed shows Fixed', async () => {
    const item = proposal(1, { payload: {
      english: 'Hakarigoto', category: 'concept', entry_note: '', marker: '',
      evidence: { form_lines: 1, term_lines: 1 }, sample_line_ids: [1],
    } as never })
    render(<ProposalDetail item={item} busy={false} error={null} onAccept={vi.fn()} onReject={vi.fn()} onRestore={vi.fn()} onRollback={vi.fn()} />)
    expect(screen.getByLabelText('Glossary kind')).toHaveValue('fixed')
  })

  it('ProposalDetail shows an error and keeps the edits', async () => {
    const item = proposal(1, {
      payload: {
        english: 'Initial',
        category: 'concept',
        entry_note: '',
        marker: '',
        evidence: { form_lines: 1, term_lines: 1 },
        sample_line_ids: [1],
      },
    })

    const { rerender } = render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    const englishInput = screen.getByLabelText('English')
    await userEvent.clear(englishInput)
    await userEvent.type(englishInput, 'Owner modified')

    rerender(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={'"秤事" is already in the glossary'}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    expect(screen.getByRole('alert')).toHaveTextContent('"秤事" is already in the glossary')
    expect(screen.getByLabelText('English')).toHaveValue('Owner modified')
  })

  it('ProposalDetail offers Restore for a rejected proposal and Roll back for an accepted one', async () => {
    const onRestore = vi.fn()
    const onRollback = vi.fn()
    const rejectedItem = proposal(1, { status: 'rejected' })

    const { rerender } = render(
      <ProposalDetail
        slug="x"
        item={rejectedItem}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={onRestore}
        onRollback={vi.fn()}
      />,
    )

    const restoreBtn = screen.getByRole('button', { name: 'Restore' })
    expect(restoreBtn).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Accept' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Reject' })).toBeNull()

    await userEvent.click(restoreBtn)
    expect(onRestore).toHaveBeenCalledWith(1)

    const acceptedItem = proposal(1, { status: 'accepted' })
    rerender(
      <ProposalDetail
        slug="x"
        item={acceptedItem}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={onRestore}
        onRollback={onRollback}
      />,
    )

    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Accept' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Reject' })).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Roll back' }))
    expect(onRollback).toHaveBeenCalledWith(1)
    expect(onRestore).toHaveBeenCalledTimes(1)
  })

  it('ProposalDetail keys: a accepts, r rejects, and typing in a field does not', async () => {
    const item = proposal(1, {
      payload: {
        english: 'Hakarigoto',
        category: 'concept',
        entry_note: '',
        marker: '',
        evidence: { form_lines: 1, term_lines: 1 },
        sample_line_ids: [1],
      },
    })
    const onAccept = vi.fn()
    const onReject = vi.fn()

    render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={onReject}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    // Press 'a' outside fields -> onAccept called
    await userEvent.keyboard('a')
    expect(onAccept).toHaveBeenCalledWith(1, {
      english: 'Hakarigoto',
      category: 'concept',
      entry_note: '',
    })

    // Press 'r' outside fields -> onReject called
    await userEvent.keyboard('r')
    expect(onReject).toHaveBeenCalledWith(1)

    // Focus input and type 'a' & 'r' -> neither is called again
    onAccept.mockClear()
    onReject.mockClear()
    const englishInput = screen.getByLabelText('English')
    await userEvent.click(englishInput)
    await userEvent.keyboard('ar')
    expect(onAccept).not.toHaveBeenCalled()
    expect(onReject).not.toHaveBeenCalled()
  })

  it('ProposalDetail passes the shown proposal id to Accept, Reject and Restore and to the A and R keys', async () => {
    const onAccept = vi.fn()
    const onReject = vi.fn()
    const onRestore = vi.fn()
    const edit = { english: 'Hakarigoto', category: 'concept', entry_note: '', kind: 'fixed' }
    const renderItem = (item: ReturnType<typeof proposal>) => (
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={onReject}
        onRestore={onRestore}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderItem(proposal(7)))
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(onAccept).toHaveBeenLastCalledWith(7, edit)
    expect(onReject).toHaveBeenLastCalledWith(7)

    await userEvent.keyboard('a')
    await userEvent.keyboard('r')
    expect(onAccept).toHaveBeenLastCalledWith(7, edit)
    expect(onReject).toHaveBeenLastCalledWith(7)
    expect(onAccept).toHaveBeenCalledTimes(2)
    expect(onReject).toHaveBeenCalledTimes(2)

    // The pane now shows another proposal: the keys follow it, not the first one.
    rerender(renderItem(proposal(9)))
    await userEvent.keyboard('a')
    await userEvent.keyboard('r')
    expect(onAccept).toHaveBeenLastCalledWith(9, edit)
    expect(onReject).toHaveBeenLastCalledWith(9)

    rerender(renderItem(proposal(11, { status: 'rejected' })))
    await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
    expect(onRestore).toHaveBeenCalledWith(11)
  })

  it('ProposalDetail fields are editable on a pending proposal and read-only on a settled one', async () => {
    const payload = {
      english: 'Hakarigoto',
      category: 'concept' as const,
      entry_note: 'A note',
      marker: '' as const,
      evidence: { form_lines: 1, term_lines: 1 },
      sample_line_ids: [1],
    }
    const renderItem = (status: 'pending' | 'accepted' | 'rejected') => (
      <ProposalDetail
        slug="x"
        item={proposal(1, { status, payload })}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderItem('pending'))
    expect(screen.getByLabelText('English')).not.toHaveAttribute('readonly')
    expect(screen.getByLabelText('Note')).not.toHaveAttribute('readonly')
    expect(screen.getByLabelText('Category')).toBeEnabled()

    for (const status of ['accepted', 'rejected'] as const) {
      rerender(renderItem(status))
      const english = screen.getByLabelText('English')
      const note = screen.getByLabelText('Note')
      const category = screen.getByLabelText('Category')
      expect(english).toHaveAttribute('readonly')
      expect(note).toHaveAttribute('readonly')
      expect(category).toBeDisabled()

      await userEvent.type(english, 'xyz')
      await userEvent.type(note, 'xyz')
      await userEvent.selectOptions(category, 'item')
      expect(english).toHaveValue('Hakarigoto')
      expect(note).toHaveValue('A note')
      expect(category).toHaveValue('concept')
    }
  })

  it('ProposalDetail shows the sample source in the normal text style, not monospace', () => {
    const item = proposal(1, {
      key: '秤事',
      samples: [
        {
          line_id: 1,
          file_path: 'scenario/first.ks',
          ordinal: 10,
          source: 'これは秤事の儀式だ',
          translation: null,
        },
      ],
    })

    const { container } = render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    const source = container.querySelector('p[lang="ja"]')
    expect(source).not.toBeNull()
    expect(source?.textContent).toBe('これは秤事の儀式だ')
    expect(source).not.toHaveClass('font-mono')
    expect(container.querySelector('.font-mono')).toBeNull()
  })

  it('ProposalDetail hides the evidence line on an accepted proposal but not on pending or rejected ones', () => {
    const payload = {
      english: 'Hakarigoto',
      category: 'concept' as const,
      entry_note: '',
      marker: '' as const,
      evidence: { form_lines: 11, term_lines: 37 },
      sample_line_ids: [1],
    }
    const renderItem = (status: 'pending' | 'accepted' | 'rejected') => (
      <ProposalDetail
        slug="x"
        item={proposal(1, { status, payload })}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderItem('pending'))
    expect(screen.getByText('Hakarigoto in 11 of 37 lines')).toBeInTheDocument()

    rerender(renderItem('rejected'))
    expect(screen.getByText('Hakarigoto in 11 of 37 lines')).toBeInTheDocument()

    rerender(renderItem('accepted'))
    expect(screen.queryByText(/in 11 of 37 lines/)).toBeNull()
  })

  it('ProposalDetail ignores a and r while an action is busy', async () => {
    const onAccept = vi.fn()
    const onReject = vi.fn()
    const item = proposal(1)
    const renderDetail = (busy: boolean) => (
      <ProposalDetail
        slug="x"
        item={item}
        busy={busy}
        error={null}
        onAccept={onAccept}
        onReject={onReject}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderDetail(false))
    rerender(renderDetail(true))

    await userEvent.keyboard('ar')
    expect(onAccept).not.toHaveBeenCalled()
    expect(onReject).not.toHaveBeenCalled()

    rerender(renderDetail(false))
    await userEvent.keyboard('a')
    expect(onAccept).toHaveBeenCalledTimes(1)
  })

  it('ProposalDetail ignores a and r on a proposal that is not pending', async () => {
    const onAccept = vi.fn()
    const onReject = vi.fn()

    const { rerender } = render(
      <ProposalDetail
        slug="x"
        item={proposal(1, { status: 'accepted' })}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={onReject}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )
    await userEvent.keyboard('ar')

    rerender(
      <ProposalDetail
        slug="x"
        item={proposal(1, { status: 'rejected' })}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={onReject}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )
    await userEvent.keyboard('ar')

    expect(onAccept).not.toHaveBeenCalled()
    expect(onReject).not.toHaveBeenCalled()
  })

  it('ProposalDetail for an existing character accepts with {style}', async () => {
    const onAccept = vi.fn()
    const item = characterProposal(1, {
      key: '愛乃亜',
      payload: {
        name: 'Menoa',
        is_new: false,
        style: 'Brisk.',
        held: { name_en: 'Menoa', gender: 'female', notes: '' },
        line_count: 48,
        sample_line_ids: [1],
      },
    })

    render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    const styleInput = screen.getByLabelText('Speaking style')
    await userEvent.clear(styleInput)
    await userEvent.type(styleInput, 'Calm and steady.')

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(onAccept).toHaveBeenCalledWith(1, { style: 'Calm and steady.' })
  })

  it('ProposalDetail for a label accepts with {name, style}', async () => {
    const onAccept = vi.fn()
    const item = characterProposal(2, {
      key: '少女A',
      payload: {
        name: 'Girl A',
        is_new: true,
        style: 'Shy.',
        held: { name_en: '', gender: '', notes: '' },
        line_count: 5,
        sample_line_ids: [2],
      },
    })

    render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    const nameInput = screen.getByLabelText('English name')
    await userEvent.clear(nameInput)
    await userEvent.type(nameInput, 'Schoolgirl A')

    const styleInput = screen.getByLabelText('Speaking style')
    await userEvent.clear(styleInput)
    await userEvent.type(styleInput, 'Timid.')

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(onAccept).toHaveBeenCalledWith(2, { name: 'Schoolgirl A', style: 'Timid.' })
  })

  it('ProposalDetail for the style guide accepts with {text} and shows no highlight or line count', async () => {
    const onAccept = vi.fn()
    const item = styleGuideProposal(3, {
      payload: {
        text: 'Guide B',
        based_on: 'Guide A',
        sample_line_ids: [],
      },
    })

    const { container } = render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    expect(screen.getByText('Style guide')).toBeInTheDocument()
    expect(screen.queryByText(/line/i)).toBeNull()
    expect(container.querySelector('mark')).toBeNull()

    const textInput = screen.getByLabelText('Proposed guide')
    await userEvent.clear(textInput)
    await userEvent.type(textInput, 'Guide C')

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(onAccept).toHaveBeenCalledWith(3, { text: 'Guide C' })
  })

  it('ProposalDetail does not highlight the speaker name in a character sample', () => {
    const item = characterProposal(4, {
      key: '少女A',
      samples: [
        {
          line_id: 1,
          file_path: 'first.ks',
          ordinal: 1,
          source: '少女A: こんにちは',
          translation: null,
        },
      ],
    })

    const { container } = render(
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />,
    )

    expect(container.querySelector('mark')).toBeNull()
  })

  it('ProposalDetail drops the owner edit when the item changes: the other item shows its own text and the first one is back to its original', async () => {
    const item1 = characterProposal(1, {
      payload: {
        name: 'Menoa',
        is_new: false,
        style: 'Style 1',
        held: { name_en: 'Menoa', gender: 'female', notes: '' },
        line_count: 10,
        sample_line_ids: [1],
      },
    })
    const item2 = characterProposal(2, {
      payload: {
        name: 'Sora',
        is_new: false,
        style: 'Style 2',
        held: { name_en: 'Sora', gender: 'female', notes: '' },
        line_count: 10,
        sample_line_ids: [2],
      },
    })
    const onAccept = vi.fn()
    const renderItem = (item: typeof item1) => (
      <ProposalDetail
        slug="x"
        item={item}
        busy={false}
        error={null}
        onAccept={onAccept}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderItem(item1))
    await userEvent.type(screen.getByLabelText('Speaking style'), ' edited')
    expect(screen.getByLabelText('Speaking style')).toHaveValue('Style 1 edited')

    rerender(renderItem(item2))
    expect(screen.getByLabelText('Speaking style')).toHaveValue('Style 2')
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(onAccept).toHaveBeenLastCalledWith(2, { style: 'Style 2' })

    rerender(renderItem(item1))
    expect(screen.getByLabelText('Speaking style')).toHaveValue('Style 1')
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(onAccept).toHaveBeenLastCalledWith(1, { style: 'Style 1' })
  })

  it('ProposalDetail character fields are editable while pending and read-only once accepted or rejected', async () => {
    const payload = {
      name: 'Girl A',
      is_new: true,
      style: 'Shy.',
      held: { name_en: '', gender: '', notes: '' },
      line_count: 5,
      sample_line_ids: [1],
    }
    const renderItem = (status: 'pending' | 'accepted' | 'rejected') => (
      <ProposalDetail
        slug="x"
        item={characterProposal(1, { status, payload })}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderItem('pending'))
    expect(screen.getByLabelText('English name')).not.toHaveAttribute('readonly')
    expect(screen.getByLabelText('Speaking style')).not.toHaveAttribute('readonly')

    for (const status of ['accepted', 'rejected'] as const) {
      rerender(renderItem(status))
      const name = screen.getByLabelText('English name')
      const style = screen.getByLabelText('Speaking style')
      expect(name).toHaveAttribute('readonly')
      expect(style).toHaveAttribute('readonly')

      await userEvent.type(name, 'xyz')
      await userEvent.type(style, 'xyz')
      expect(name).toHaveValue('Girl A')
      expect(style).toHaveValue('Shy.')
    }
  })

  it('ProposalDetail style guide text is editable while pending and read-only once accepted or rejected', async () => {
    const renderItem = (status: 'pending' | 'accepted' | 'rejected') => (
      <ProposalDetail
        slug="x"
        item={styleGuideProposal(1, { status })}
        busy={false}
        error={null}
        onAccept={vi.fn()}
        onReject={vi.fn()}
        onRestore={vi.fn()}
        onRollback={vi.fn()}
      />
    )

    const { rerender } = render(renderItem('pending'))
    expect(screen.getByLabelText('Proposed guide')).not.toHaveAttribute('readonly')

    for (const status of ['accepted', 'rejected'] as const) {
      rerender(renderItem(status))
      const proposed = screen.getByLabelText('Proposed guide')
      expect(proposed).toHaveAttribute('readonly')

      await userEvent.type(proposed, 'xyz')
      expect(proposed).toHaveValue('Guide B')
    }
  })
})


describe('ProposalDetail live entry', () => {
  const live = (state: 'same' | 'edited' | 'missing') => ({
    state,
    ...(state === 'missing'
      ? {}
      : {
          entry: {
            id: 1,
            source_term: '秤事1',
            target_term: 'Weighing',
            category: 'concept' as const,
            notes: 'Edited note',
            kind: 'flexible' as const,
            forms: [{ text: 'Weighing', when_note: 'in rites', status: 'listed', origin: 'owner' }],
          },
        }),
  })
  const accepted = (state: 'same' | 'edited' | 'missing') => {
    const base = proposal(1, { status: 'accepted' })
    return { ...base, payload: { ...base.payload, live: live(state) } }
  }
  const view = (item: Parameters<typeof ProposalDetail>[0]['item']) =>
    render(
      <MemoryRouter>
        <ProposalDetail slug="x" item={item} busy={false} error={null} onAccept={vi.fn()} onReject={vi.fn()} onRestore={vi.fn()} onRollback={vi.fn()} />
      </MemoryRouter>,
    )

  it('disables Roll back on an edited proposal and says why', () => {
    view(accepted('edited'))
    expect(screen.getByRole('button', { name: 'Roll back' })).toBeDisabled()
    expect(screen.getByText('Edited in Glossary since it was accepted. Change it there.')).toBeInTheDocument()
    expect(screen.getByText('Edited in Glossary since accepted')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'In the glossary now' })).toBeInTheDocument()
  })

  it('keeps Roll back enabled for a missing entry and says it is gone', () => {
    view(accepted('missing'))
    expect(screen.getByText('No longer in the glossary.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Roll back' })).toBeEnabled()
  })

  it('notes an edited style guide, links to it and disables Roll back', () => {
    const base = styleGuideProposal(2, { status: 'accepted' })
    view({ ...base, payload: { ...base.payload, live: { state: 'edited' } } })
    expect(screen.getByText('The style guide was edited since this was accepted.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open Style guide' })).toHaveAttribute('href', '/p/x/settings/style-guide')
    expect(screen.getByRole('button', { name: 'Roll back' })).toBeDisabled()
    const reason = screen.getByText('Edited in Style guide since it was accepted. Change it there.')
    expect(screen.getByRole('button', { name: 'Roll back' })).toHaveAttribute('aria-describedby', reason.id)
    expect(reason.id).not.toBe('')
  })

  it('leaves a same proposal exactly as today', () => {
    view(accepted('same'))
    expect(screen.getByRole('button', { name: 'Roll back' })).toBeEnabled()
    expect(screen.queryByRole('heading', { name: 'In the glossary now' })).toBeNull()
    expect(screen.getByLabelText('English')).toBeInTheDocument()
  })
})
