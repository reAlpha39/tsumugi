import { render, screen } from '@testing-library/react'
import { SaveRow } from './projectSave'

test.each([null, 'Import again below.'])('Saved is muted, with note %s', (note) => {
  const state = { busy: false, saved: true, error: null } as React.ComponentProps<typeof SaveRow>['state']
  render(<SaveRow label="Save" state={state} onSave={() => {}} note={note} />)
  expect(screen.getByRole('status')).toHaveClass('text-muted')
})
