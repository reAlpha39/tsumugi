import { describe, expect, it } from 'vitest'
import { characterProposal, proposal, styleGuideProposal } from '../../test/factories'
import { initialEdit } from './proposalEdit'

describe('initialEdit', () => {
  it('initialEdit returns the fields the pane edits for each kind', () => {
    const gloss = proposal(1, {
      payload: {
        english: 'Hakarigoto',
        category: 'concept',
        entry_note: 'note 1',
        marker: '',
        evidence: { form_lines: 1, term_lines: 1 },
        sample_line_ids: [1],
      },
    })
    expect(initialEdit(gloss)).toEqual({
      english: 'Hakarigoto',
      category: 'concept',
      entry_note: 'note 1',
    })

    const charExisting = characterProposal(2, {
      payload: {
        name: 'Menoa',
        is_new: false,
        style: 'Brisk and teasing.',
        held: { name_en: 'Menoa', gender: 'female', notes: '' },
        line_count: 48,
        sample_line_ids: [2],
      },
    })
    expect(initialEdit(charExisting)).toEqual({
      style: 'Brisk and teasing.',
    })

    const charNew = characterProposal(3, {
      payload: {
        name: 'Girl A',
        is_new: true,
        style: 'Shy.',
        held: { name_en: '', gender: '', notes: '' },
        line_count: 5,
        sample_line_ids: [3],
      },
    })
    expect(initialEdit(charNew)).toEqual({
      name: 'Girl A',
      style: 'Shy.',
    })

    const guide = styleGuideProposal(4, {
      payload: {
        text: 'Guide B',
        based_on: 'Guide A',
        sample_line_ids: [],
      },
    })
    expect(initialEdit(guide)).toEqual({
      text: 'Guide B',
    })
  })
})
