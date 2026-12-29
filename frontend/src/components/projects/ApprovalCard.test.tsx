import { beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HostActionsContext } from '../../context'
import * as api from '../../services/api'
import { ApprovalCard } from './ApprovalCard'
import { findToast, mountToaster, toastTone } from '../../test/toast'

const approval: api.ExtractApproval = { id: 3, program: 'tool.exe', sha256: 'abc123', url: 'https://example.com/tool.exe', args: ['--input', 'game.xp3'], reason: 'Extract the scripts', state: 'pending' }
const show = (item = approval, hostActions = true, onAnswered = vi.fn()) => render(<HostActionsContext.Provider value={hostActions}><ApprovalCard slug="s" jobId={7} approval={item} onAnswered={onAnswered} /></HostActionsContext.Provider>)

test('shows program, source, hash, arguments and why', () => {
  show()
  for (const text of ['The agent wants to run a downloaded program', 'Program', 'tool.exe', 'From', 'https://example.com/tool.exe', 'SHA-256', 'abc123', 'Arguments', '--input', 'game.xp3', 'Why', 'Extract the scripts', 'Allow lets it run this file for the rest of this run, whatever its arguments.']) expect(screen.getByText(text)).toBeInTheDocument()
})
test('shows Made in downloads when there is no URL', () => {
  show({ ...approval, url: null })
  expect(screen.getByText('Made in downloads')).toBeInTheDocument()
})
test.each([['Allow', true], ['Deny', false]] as const)('%s posts the answer once and disables both while out', async (label, allow) => {
  let resolve!: () => void
  const answer = vi.spyOn(api, 'answerExtractApproval').mockReturnValue(new Promise<void>(r => { resolve = r }))
  const onAnswered = vi.fn()
  show(approval, true, onAnswered)
  await userEvent.click(screen.getByRole('button', { name: label }))
  expect(answer).toHaveBeenCalledOnce()
  expect(answer).toHaveBeenCalledWith('s', { job_id: 7, approval_id: 3, allow })
  expect(screen.getByRole('button', { name: 'Allow' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Deny' })).toBeDisabled()
  resolve()
  await vi.waitFor(() => expect(onAnswered).toHaveBeenCalledOnce())
  expect(await findToast()).toHaveTextContent(allow ? 'Program allowed.' : 'Program denied.')
})
test('a 409 warns that it was already answered', async () => {
  vi.spyOn(api, 'answerExtractApproval').mockRejectedValue(new api.ApiError(409, null))
  show()
  await userEvent.click(screen.getByRole('button', { name: 'Allow' }))
  expect(await findToast()).toHaveTextContent('Already answered.')
  expect(toastTone()).toBe('warning')
})
test('buttons are disabled with the host-only note on a LAN device without host actions', () => {
  show(approval, false)
  expect(screen.getByRole('button', { name: 'Allow' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Deny' })).toBeDisabled()
  expect(screen.getByText(/Turn on Allow host actions from the LAN/)).toBeInTheDocument()
})

beforeEach(mountToaster)
