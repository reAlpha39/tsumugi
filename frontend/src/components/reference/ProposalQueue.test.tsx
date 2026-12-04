import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { characterProposal, proposalsOut, styleGuideProposal } from '../../test/factories'
import { ProposalQueue } from './ProposalQueue'

const props = { slug: 's', reloadKey: 0, onChanged: vi.fn(), onDirtyChange: vi.fn() }

describe('ProposalQueue', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    props.onChanged.mockClear()
  })

  test('lists pending and flagged character proposals and accepts the selected one, then calls onChanged', async () => {
    const a = characterProposal(1, { key: '一登', status: 'pending' })
    const b = characterProposal(2, { key: '二乃', status: 'flagged' })
    const c = characterProposal(3, { key: '三', status: 'accepted' })
    const get = vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([a, b, c]))
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...a, status: 'accepted' })

    render(<ProposalQueue {...props} kind="character" />)

    const queue = await screen.findByRole('region', { name: 'Queue' })
    expect(get).toHaveBeenCalledWith('s', 'character')
    expect(within(queue).getByText('一登')).toBeInTheDocument()
    expect(within(queue).getByText('二乃')).toBeInTheDocument()
    expect(within(queue).queryByText('三')).toBeNull()

    await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
    await waitFor(() => expect(accept).toHaveBeenCalledWith('s', 1, expect.anything()))
    await waitFor(() => expect(props.onChanged).toHaveBeenCalledTimes(1))
  })

  test('style guide chips include Edited since; character chips do not', async () => {
    const vi1 = vi.spyOn(api, 'getProposals')
    vi1.mockResolvedValueOnce(proposalsOut([styleGuideProposal(1)]))
    const { unmount } = render(<ProposalQueue {...props} kind="style_guide" />)
    expect(await screen.findByRole('button', { name: /Edited since/ })).toBeInTheDocument()
    unmount()

    vi1.mockResolvedValueOnce(proposalsOut([characterProposal(1)]))
    render(<ProposalQueue {...props} kind="character" />)
    expect(await screen.findByRole('button', { name: /Pending/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Edited since/ })).toBeNull()
  })
})
