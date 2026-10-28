import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TemplateCard } from './TemplateCard'
import { initialStage, withEdit } from './studioState'

test('shows the selected part, variable chips and dirty pill after reset', async () => {
  const onPart = vi.fn()
  const state = withEdit(initialStage({ system: 'system', user: 'user' }), 'system', 'edited')
  render(<TemplateCard stage="review" state={state} part="system" onPart={onPart} onEdit={vi.fn()} onSave={vi.fn()} onDiscard={vi.fn()} onReset={vi.fn()} error={null} variables={['name']}><div>Preview</div></TemplateCard>)
  expect(screen.getByLabelText('System prompt')).toHaveValue('edited')
  expect(screen.getByText('{{name}}')).toBeInTheDocument()
  expect(screen.getByText('Unsaved edit').compareDocumentPosition(screen.getByRole('button', { name: 'Reset to default' })) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'User' }))
  expect(onPart).toHaveBeenCalledWith('user')
})

test('confirms saving an edit with an unreadable answer', async () => {
  const saved = { system: 'old', user: 'user' }
  const edit = { system: 'new', user: 'user' }
  const state = { ...initialStage(saved), edit, columns: [saved, edit], cells: [{ line_id: 1, column: 1, status: 'no_answer' as const, action: null, text: null, note: null, detail: null, reason: null, tokens_in: null, tokens_out: null }] }
  const onSave = vi.fn()
  render(<TemplateCard stage="review" state={state} part="system" onPart={vi.fn()} onEdit={vi.fn()} onSave={onSave} onDiscard={vi.fn()} onReset={vi.fn()} error={null} variables={[]}><div /></TemplateCard>)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByText('Some answers to this edit could not be read. Save anyway?')).toBeInTheDocument()
  expect(onSave).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save anyway' }))
  expect(onSave).toHaveBeenCalledOnce()
})
