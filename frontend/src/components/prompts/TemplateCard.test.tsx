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

const baseProps = { stage: 'review' as const, onPart: vi.fn(), onEdit: vi.fn(), onSave: vi.fn(), onDiscard: vi.fn(), onReset: vi.fn(), error: null, variables: [], children: <div /> }

test('the editor has a fixed height and a visible label that names it', () => {
  const state = initialStage({ system: 'system', user: 'user' })
  const view = render(<TemplateCard {...baseProps} state={state} part="system" />)
  const editor = screen.getByLabelText('System prompt')
  expect(editor).toHaveClass('h-[250px]', 'resize-none')
  expect(screen.getByText('System prompt').tagName).toBe('LABEL')
  view.rerender(<TemplateCard {...baseProps} state={state} part="user" />)
  expect(screen.getByLabelText('User template')).toHaveValue('user')
  expect(screen.getByText('User template').tagName).toBe('LABEL')
})

test('the pressed part looks pressed and the other does not', () => {
  const state = initialStage({ system: 'system', user: 'user' })
  render(<TemplateCard {...baseProps} state={state} part="user" />)
  const user = screen.getByRole('button', { name: 'User' })
  const system = screen.getByRole('button', { name: 'System' })
  expect(user).toHaveAttribute('aria-pressed', 'true')
  expect(user).toHaveClass('bg-indigo-tint', 'text-indigo', 'font-semibold')
  expect(system).toHaveAttribute('aria-pressed', 'false')
  expect(system).not.toHaveClass('bg-indigo-tint')
  expect(system).not.toHaveClass('font-semibold')
})

test('the unsaved pill is ochre, the variable chips are indigo and the save error is crimson', () => {
  const state = withEdit(initialStage({ system: 'system', user: 'user' }), 'system', 'edited')
  render(<TemplateCard {...baseProps} state={state} part="system" variables={['name']} error="unknown variable for review: box" />)
  expect(screen.getByText('Unsaved edit')).toHaveClass('bg-ochre-tint', 'text-ochre-ink')
  expect(screen.getByText('{{name}}')).toHaveClass('bg-indigo-tint', 'text-indigo', 'font-mono')
  expect(screen.getByRole('alert')).toHaveClass('text-crimson')
  expect(screen.getByRole('group', { name: 'Prompt part' })).toContainElement(screen.getByRole('button', { name: 'System' }))
})
