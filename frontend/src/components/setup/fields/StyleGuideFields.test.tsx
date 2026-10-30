import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { styleGuideProposal } from '../../../test/factories'
import { StyleGuideFields } from './StyleGuideFields'

describe('StyleGuideFields', () => {
  it('StyleGuideFields shows the current guide read-only beside the editable proposed text', async () => {
    const item = styleGuideProposal(1, {
      payload: {
        text: 'Proposed guide text',
        based_on: 'Current guide text',
        sample_line_ids: [],
      },
    })
    const onChange = vi.fn()

    render(
      <StyleGuideFields
        item={item}
        edit={{ text: 'Proposed guide text' }}
        readOnly={false}
        onChange={onChange}
      />,
    )

    const current = screen.getByLabelText('Current guide')
    const grid = current.parentElement!.parentElement!
    expect(grid).toHaveClass('@min-[720px]:grid-cols-2')
    expect(grid.parentElement).toHaveClass('@container')
    expect(current).toHaveValue('Current guide text')
    expect(current).toHaveAttribute('readOnly')

    const proposed = screen.getByLabelText('Proposed guide')
    expect(proposed).toHaveValue('Proposed guide text')
    expect(proposed).not.toHaveAttribute('readOnly')

    await userEvent.type(proposed, '!')
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ text: expect.any(String) }))
  })
})
