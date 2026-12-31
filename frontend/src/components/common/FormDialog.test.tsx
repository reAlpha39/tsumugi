import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef, useState } from 'react'
import { expect, test, vi } from 'vitest'
import { FormDialog, type DialogQuestion, type FormDialogProps } from './FormDialog'

type Over = Partial<FormDialogProps> & { onDismiss?: () => void }

function Dialog({ onClose, onDismiss, ...over }: Over & { onClose: () => void }) {
  const [text, setText] = useState('')
  const [asking, setAsking] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const removeRef = useRef<HTMLButtonElement>(null)
  const question: DialogQuestion | null = asking
    ? { text: 'Remove it?', confirmLabel: 'Remove', onConfirm: vi.fn(), onDismiss: () => { onDismiss?.(); setAsking(false) }, returnFocus: removeRef }
    : null
  return (
    <FormDialog
      heading="Heading"
      dirty={text !== ''}
      busy={false}
      saveLabel="Save"
      onSave={vi.fn()}
      onClose={onClose}
      initialFocus={inputRef}
      footerStart={onDismiss && <button ref={removeRef} type="button" onClick={() => setAsking(true)}>Ask</button>}
      question={question}
      {...over}
    >
      <label>Japanese<input ref={inputRef} value={text} onChange={(e) => setText(e.target.value)} /></label>
    </FormDialog>
  )
}

function Harness(props: Over) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>Open</button>
      {open && <Dialog {...props} onClose={() => { props.onClose?.(); setOpen(false) }} />}
    </>
  )
}

async function show(over: Over = {}) {
  const onClose = vi.fn()
  const user = userEvent.setup()
  const view = render(<Harness onClose={onClose} {...over} />)
  await user.click(screen.getByRole('button', { name: 'Open' }))
  return { user, onClose, ...view }
}

const button = (name: string) => screen.getByRole('button', { name })

test('focus starts in the first field and returns to the opener on close', async () => {
  const { user } = await show()
  expect(screen.getByLabelText('Japanese')).toHaveFocus()
  await user.click(button('Close'))
  expect(button('Open')).toHaveFocus()
})

test('Tab wraps inside the dialog', async () => {
  const { user } = await show()
  button('Save').focus()
  await user.tab()
  expect(button('Close')).toHaveFocus()
  await user.tab({ shift: true })
  expect(button('Save')).toHaveFocus()
})

test('Escape, Close, Cancel and the backdrop close at once when clean', async () => {
  const closers: ((s: Awaited<ReturnType<typeof show>>) => unknown)[] = [
    (s) => s.user.keyboard('{Escape}'),
    (s) => s.user.click(button('Close')),
    (s) => s.user.click(button('Cancel')),
    () => fireEvent.mouseDown(screen.getByRole('dialog').parentElement as Element),
  ]
  for (const close of closers) {
    const s = await show()
    await close(s)
    expect(s.onClose).toHaveBeenCalledTimes(1)
    expect(screen.queryByText('Discard changes?')).toBeNull()
    s.unmount()
  }
})

test('a dirty dialog asks first; Keep editing keeps the text, Discard closes', async () => {
  const { user, onClose } = await show()
  await user.type(screen.getByLabelText('Japanese'), 'x')
  await user.keyboard('{Escape}')
  expect(screen.getByText('Discard changes?')).toBeInTheDocument()
  expect(button('Keep editing')).toHaveFocus()
  expect(onClose).not.toHaveBeenCalled()
  await user.click(button('Keep editing'))
  expect(screen.getByLabelText('Japanese')).toHaveValue('x')
  expect(screen.getByLabelText('Japanese')).toHaveFocus()
  await user.keyboard('{Escape}')
  await user.click(button('Discard'))
  expect(onClose).toHaveBeenCalledTimes(1)
})

test('Escape during IME composition does nothing', async () => {
  const { user, onClose } = await show()
  await user.type(screen.getByLabelText('Japanese'), 'x')
  fireEvent.keyDown(window, { key: 'Escape', isComposing: true })
  expect(onClose).not.toHaveBeenCalled()
  expect(screen.queryByText('Discard changes?')).toBeNull()
})

test('Escape that Safari sends to cancel a kana conversion (keyCode 229) does nothing', async () => {
  const { user, onClose } = await show()
  await user.type(screen.getByLabelText('Japanese'), 'x')
  fireEvent.keyDown(window, { key: 'Escape', keyCode: 229 })
  expect(onClose).not.toHaveBeenCalled()
  expect(screen.queryByText('Discard changes?')).toBeNull()
})

test('busy disables Close, Cancel and save, and Escape does nothing', async () => {
  const { user, onClose } = await show({ busy: true })
  for (const name of ['Close', 'Cancel', 'Save']) expect(button(name)).toBeDisabled()
  await user.keyboard('{Escape}')
  expect(onClose).not.toHaveBeenCalled()
})

test('saveDisabled disables only the save button', async () => {
  await show({ saveDisabled: true })
  expect(button('Save')).toBeDisabled()
  expect(button('Close')).toBeEnabled()
  expect(button('Cancel')).toBeEnabled()
})

test('it reports dirty, and false on unmount', async () => {
  const onDirtyChange = vi.fn()
  const { user, unmount } = await show({ onDirtyChange })
  await user.type(screen.getByLabelText('Japanese'), 'x')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  unmount()
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('the dialog is named by its heading', async () => {
  await show()
  expect(screen.getByRole('dialog', { name: 'Heading' })).toBeInTheDocument()
})

test('Escape on a question dismisses it and focus returns to where it was asked', async () => {
  const onDismiss = vi.fn()
  const { user, onClose } = await show({ onDismiss })
  await user.click(button('Ask'))
  expect(button('Cancel')).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(onDismiss).toHaveBeenCalledTimes(1)
  expect(onClose).not.toHaveBeenCalled()
  expect(button('Ask')).toHaveFocus()
})

test('closing a dirty dialog over a question replaces it with the discard question', async () => {
  const onDismiss = vi.fn()
  const { user } = await show({ onDismiss })
  await user.type(screen.getByLabelText('Japanese'), 'x')
  await user.click(button('Ask'))
  await user.click(button('Close'))
  expect(onDismiss).toHaveBeenCalledTimes(1)
  expect(screen.queryByText('Remove it?')).toBeNull()
  expect(screen.getByText('Discard changes?')).toBeInTheDocument()
  expect(button('Keep editing')).toHaveFocus()
})

test('noCancel leaves only the save button in the footer', async () => {
  const { user, onClose } = await show({ noCancel: true, saveLabel: 'Done' })
  expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument()
  expect(button('Done')).toBeEnabled()
  await user.keyboard('{Escape}')
  expect(onClose).toHaveBeenCalled()
})

test('it is 640px wide at most and has no strip unless asked', async () => {
  await show()
  expect(screen.getByRole('dialog')).toHaveClass('max-w-160')
  expect(screen.getByRole('contentinfo').previousElementSibling).toContainElement(screen.getByLabelText('Japanese'))
})

test('narrow is 480px at most, and the strip stands between the body and the footer', async () => {
  await show({ narrow: true, strip: <p>Strip</p> })
  expect(screen.getByRole('dialog')).toHaveClass('max-w-120', 'max-[720px]:max-w-none')
  expect(screen.getByRole('dialog')).not.toHaveClass('max-w-160')
  const strip = screen.getByRole('contentinfo').previousElementSibling!
  expect(strip).toHaveTextContent('Strip')
  expect(strip.previousElementSibling).toContainElement(screen.getByLabelText('Japanese'))
})
