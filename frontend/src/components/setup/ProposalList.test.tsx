import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { characterProposal, proposal, styleGuideProposal } from '../../test/factories'
import { ProposalList } from './ProposalList'

describe('ProposalList', () => {
  const chips = [
    { key: 'pending', label: 'Pending', count: 3 },
    { key: 'accepted', label: 'Accepted', count: 1 },
    { key: 'rejected', label: 'Rejected', count: 1 },
  ]

  it('ProposalList shows the term, the English and the right pill', () => {
    const p1 = proposal(1, {
      key: '秤事',
      payload: {
        english: 'Hakarigoto',
        category: 'concept',
        entry_note: '',
        marker: 'drift',
        evidence: { form_lines: 11, term_lines: 37 },
        sample_line_ids: [1],
      },
    })
    const p2 = proposal(2, {
      key: '聖杯',
      status: 'accepted',
      payload: {
        english: 'Holy Grail',
        category: 'item',
        entry_note: '',
        marker: '',
        evidence: { form_lines: 5, term_lines: 5 },
        sample_line_ids: [2],
      },
    })
    const p3 = proposal(3, {
      key: '概念',
      status: 'pending',
      payload: {
        english: 'Concept',
        category: 'concept',
        entry_note: '',
        marker: '',
        evidence: { form_lines: 2, term_lines: 2 },
        sample_line_ids: [3],
      },
    })
    const p4 = proposal(4, {
      key: '堅い',
      status: 'pending',
      payload: {
        english: 'Stiff term',
        category: 'other',
        entry_note: '',
        marker: 'stiff',
        evidence: { form_lines: 3, term_lines: 3 },
        sample_line_ids: [4],
      },
    })
    const p5 = proposal(5, {
      key: '却下',
      status: 'rejected',
      payload: {
        english: 'Rejected term',
        category: 'location',
        entry_note: '',
        marker: '',
        evidence: { form_lines: 1, term_lines: 1 },
        sample_line_ids: [5],
      },
    })

    render(
      <ProposalList
        items={[p1, p2, p3, p4, p5]}
        selectedId={1}
        onSelect={vi.fn()}
        chips={chips}
        filter="pending"
        onFilter={vi.fn()}
      />,
    )

    const queue = screen.getByRole('region', { name: 'Queue' })

    // Terms with lang="ja"
    expect(within(queue).getByText('秤事')).toHaveAttribute('lang', 'ja')
    expect(within(queue).getByText('聖杯')).toHaveAttribute('lang', 'ja')
    expect(within(queue).getByText('概念')).toHaveAttribute('lang', 'ja')

    // English renderings
    expect(within(queue).getByText('Hakarigoto')).toBeInTheDocument()
    expect(within(queue).getByText('Holy Grail')).toBeInTheDocument()
    expect(within(queue).getByText('Concept')).toBeInTheDocument()

    // Pills in queue
    expect(within(queue).getByText('Drift')).toBeInTheDocument()
    expect(within(queue).getByText('Accepted')).toBeInTheDocument()
    expect(within(queue).getByText('concept')).toBeInTheDocument()
    expect(within(queue).getByText('Stiff')).toBeInTheDocument()
    expect(within(queue).getByText('Rejected')).toBeInTheDocument()
  })

  it('ProposalList calls onSelect and onFilter', async () => {
    const p1 = proposal(1, { key: '秤事' })
    const p2 = proposal(2, { key: '聖杯' })
    const onSelect = vi.fn()
    const onFilter = vi.fn()

    render(
      <ProposalList
        items={[p1, p2]}
        selectedId={1}
        onSelect={onSelect}
        chips={chips}
        filter="pending"
        onFilter={onFilter}
      />,
    )

    const queue = screen.getByRole('region', { name: 'Queue' })

    // Row selection and aria-current
    const row1 = within(queue).getByText('秤事').closest('button')
    const row2 = within(queue).getByText('聖杯').closest('button')
    expect(row1).toHaveAttribute('data-layout-multiline')
    expect(row1).toHaveAttribute('aria-current', 'true')
    expect(row2).not.toHaveAttribute('aria-current')

    await userEvent.click(row2!)
    expect(onSelect).toHaveBeenCalledWith(2)

    // Filter chip click
    const acceptedChip = screen.getByRole('button', { name: /^Accepted/ })
    await userEvent.click(acceptedChip)
    expect(onFilter).toHaveBeenCalledWith('accepted')
  })

  it('ProposalList shows a New speaker row with its proposed name, a style row with its start, and a Style guide row', () => {
    const c1 = characterProposal(1, {
      key: '少女A',
      status: 'pending',
      payload: {
        name: 'Girl A',
        is_new: true,
        style: 'Shy.',
        held: { name_en: '', gender: '', notes: '' },
        line_count: 5,
        sample_line_ids: [1],
      },
    })
    const longStyle = 'Speaks with formal court Japanese, never using contractions. Extra context.'
    const c2 = characterProposal(2, {
      key: '愛乃亜',
      status: 'pending',
      payload: {
        name: 'Menoa',
        is_new: false,
        style: longStyle,
        held: { name_en: 'Menoa', gender: 'female', notes: '' },
        line_count: 48,
        sample_line_ids: [2],
      },
    })
    const sg = styleGuideProposal(3, {
      key: 'style_guide',
      status: 'pending',
      note: 'Keep Kirikiri script formatting and title case.',
      payload: {
        text: 'Guide B',
        based_on: 'Guide A',
        sample_line_ids: [],
      },
    })

    render(
      <ProposalList
        items={[c1, c2, sg]}
        selectedId={null}
        onSelect={vi.fn()}
        chips={chips}
        filter="pending"
        onFilter={vi.fn()}
      />,
    )

    const queue = screen.getByRole('region', { name: 'Queue' })
    expect(within(queue).getByText('少女A')).toBeInTheDocument()
    expect(within(queue).getByText('Girl A')).toBeInTheDocument()
    expect(within(queue).getByText('New speaker')).toBeInTheDocument()

    expect(within(queue).getByText('愛乃亜')).toBeInTheDocument()
    expect(within(queue).getByText(longStyle.slice(0, 60))).toBeInTheDocument()

    expect(within(queue).getByText('Style guide')).toBeInTheDocument()
    expect(
      within(queue).getByText('Keep Kirikiri script formatting and title case.'),
    ).toBeInTheDocument()
  })

  it('marks a flagged character proposal as Flagged', () => {
    const flagged = characterProposal(1, {
      key: '少女A',
      status: 'flagged',
      note: 'Flagged by the name check: name reading conflicts with 常坂一登 = Ichito Tokisaka',
      payload: {
        name: 'Girl A',
        is_new: true,
        style: 'Shy.',
        held: { name_en: '', gender: '', notes: '' },
        line_count: 5,
        sample_line_ids: [1],
      },
    })

    render(
      <ProposalList items={[flagged]} selectedId={null} onSelect={vi.fn()} chips={chips} filter="pending" onFilter={vi.fn()} />,
    )

    const row = within(screen.getByRole('region', { name: 'Queue' })).getByRole('listitem')
    expect(within(row).getByText('Flagged')).toBeInTheDocument()
    expect(within(row).queryByText('New speaker')).not.toBeInTheDocument()
  })

  it('ProposalList shows no pill on a pending existing-character row or a pending style guide row', () => {
    const existing = characterProposal(1, { key: '愛乃亜', status: 'pending' })
    const sg = styleGuideProposal(2, { status: 'pending', note: 'Keep honorifics.' })

    render(
      <ProposalList
        items={[existing, sg]}
        selectedId={null}
        onSelect={vi.fn()}
        chips={chips}
        filter="pending"
        onFilter={vi.fn()}
      />,
    )

    const [characterRow, styleRow] = within(screen.getByRole('region', { name: 'Queue' })).getAllByRole(
      'listitem',
    )
    // the row text is the title and the subtitle and nothing else
    expect(characterRow.textContent).toBe('愛乃亜Brisk and teasing.')
    expect(styleRow.textContent).toBe('Style guideKeep honorifics.')
  })

  it('ProposalList shows the Accepted and Rejected pills on character rows and style guide rows', () => {
    const items = [
      characterProposal(1, { key: '愛乃亜', status: 'accepted' }),
      characterProposal(2, { key: '少女A', status: 'rejected' }),
      styleGuideProposal(3, { status: 'accepted', note: 'Guide one.' }),
      styleGuideProposal(4, { status: 'rejected', note: 'Guide two.' }),
    ]

    render(
      <ProposalList
        items={items}
        selectedId={null}
        onSelect={vi.fn()}
        chips={chips}
        filter="accepted"
        onFilter={vi.fn()}
      />,
    )

    const rows = within(screen.getByRole('region', { name: 'Queue' })).getAllByRole('listitem')
    expect(within(rows[0]).getByText('Accepted')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Rejected')).toBeInTheDocument()
    expect(within(rows[2]).getByText('Accepted')).toBeInTheDocument()
    expect(within(rows[3]).getByText('Rejected')).toBeInTheDocument()
  })
  describe('live glossary state', () => {
    const entry = (target_term: string, forms: { text: string; status: string }[] = []) => ({
      id: 9,
      source_term: '飼い主くん',
      target_term,
      category: 'concept' as const,
      notes: '',
      kind: 'fixed' as const,
      forms: forms.map((f) => ({ ...f, when_note: '', origin: 'owner' })),
    })
    const accepted = (key: string, english: string, live: unknown) => {
      const base = proposal(1, { key, status: 'accepted' })
      return { ...base, payload: { ...base.payload, english, live } } as ReturnType<typeof proposal>
    }
    const renderOne = (item: ReturnType<typeof proposal>) => {
      render(<ProposalList items={[item]} selectedId={null} onSelect={vi.fn()} chips={chips} filter="accepted" onFilter={vi.fn()} />)
      return within(screen.getByRole('region', { name: 'Queue' })).getByRole('button')
    }

    it('shows Edited in Glossary and the live entry for an edited proposal', () => {
      const row = renderOne(accepted('飼い主くん', 'Owner-kun', { state: 'edited', entry: entry('owner') }))
      expect(within(row).getByText('Edited in Glossary')).toBeInTheDocument()
      expect(within(row).queryByText('Accepted')).toBeNull()
      expect(row).toHaveTextContent('Now 飼い主くん → owner')
      expect(row).toHaveTextContent('· proposed Owner-kun')
      expect(row.querySelector('s')).toBeNull()
    })

    it('lists listed forms after the main English, not pending ones', () => {
      const row = renderOne(
        accepted('叔母さん', 'Aunt', {
          state: 'edited',
          entry: { ...entry('Aunt', [{ text: 'Auntie', status: 'listed' }, { text: 'Auntie-san', status: 'pending' }]), source_term: '叔母さん' },
        }),
      )
      expect(row).toHaveTextContent('Now 叔母さん → Aunt, Auntie ·')
      expect(row).not.toHaveTextContent('Auntie-san')
    })

    it('shows Removed from Glossary for a missing entry and keeps the proposed English', () => {
      const row = renderOne(accepted('飼い主くん', 'Owner-kun', { state: 'missing' }))
      expect(within(row).getByText('Removed from Glossary')).toBeInTheDocument()
      expect(row).toHaveTextContent('Owner-kun')
      expect(within(row).queryByText('Owner-kun')?.tagName).not.toBe('S')
    })

    it('keeps Accepted for a same proposal', () => {
      const row = renderOne(accepted('飼い主くん', 'Owner-kun', { state: 'same', entry: entry('Owner-kun') }))
      expect(within(row).getByText('Accepted')).toBeInTheDocument()
      expect(row).toHaveTextContent('Owner-kun')
    })

    it('marks an edited style guide', () => {
      const sg = styleGuideProposal(2, { status: 'accepted' })
      const row = renderOne({ ...sg, payload: { ...sg.payload, live: { state: 'edited' } } } as unknown as ReturnType<typeof proposal>)
      expect(within(row).getByText('Edited in Style guide')).toBeInTheDocument()
    })
  })
})
