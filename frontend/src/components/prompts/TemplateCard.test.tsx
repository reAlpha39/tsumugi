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

test('typing clears the unreadable-answer warning and brings Save back', async () => {
  const saved = { system: 'old', user: 'user' }
  const edit = { system: 'new', user: 'user' }
  const cell = { line_id: 1, column: 1, status: 'no_answer' as const, action: null, text: null, note: null, detail: null, reason: null, tokens_in: null, tokens_out: null }
  const state = { ...initialStage(saved), edit, columns: [saved, edit], cells: [cell] }
  const onSave = vi.fn()
  const onEdit = vi.fn()
  render(<TemplateCard {...baseProps} state={state} part="system" onSave={onSave} onEdit={onEdit} />)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByText('Some answers to this edit could not be read. Save anyway?')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('System prompt'), 'x')
  expect(onEdit).toHaveBeenCalled()
  expect(screen.queryByText('Some answers to this edit could not be read. Save anyway?')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument()
  expect(onSave).not.toHaveBeenCalled()
})

test('Save and Discard are disabled while there is no unsaved edit, Reset to default is not', async () => {
  const onSave = vi.fn()
  const clean = initialStage({ system: 'system', user: 'user' })
  const view = render(<TemplateCard {...baseProps} state={clean} part="system" onSave={onSave} />)
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Discard' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Reset to default' })).toBeEnabled()
  expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).not.toHaveBeenCalled()
  view.rerender(<TemplateCard {...baseProps} state={withEdit(clean, 'system', 'changed')} part="system" onSave={onSave} />)
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Discard' })).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledOnce()
})

test('an edit equal to the saved text is not an unsaved edit', () => {
  const saved = { system: 'system', user: 'user' }
  render(<TemplateCard {...baseProps} state={{ ...initialStage(saved), edit: { ...saved } }} part="system" />)
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument()
})

test('stacks editor and preview in narrow cards and wraps variable chips', () => {
  const state = initialStage({ system: 'system', user: 'user' })
  render(<TemplateCard {...baseProps} state={state} part="system" variables={['name']}><div>Preview</div></TemplateCard>)
  const grid = screen.getByLabelText('System prompt').parentElement?.parentElement
  expect(grid).toHaveClass('grid-cols-1', '@min-[900px]:grid-cols-2')
  expect(grid?.parentElement).toHaveClass('@container')
  expect(screen.getByText('{{name}}').parentElement).toHaveClass('flex', 'flex-wrap')
})
