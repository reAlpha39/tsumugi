import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { renderWithDataRouter } from '../../test/dataRouter'
import { SettingsNav } from './SettingsNav'

test('the section select groups the configuration sections and follows the route', async () => {
  const { router } = renderWithDataRouter(
    <Routes>
      <Route path="/p/:slug/settings/*" element={<SettingsNav slug="x" counts={{}} />} />
    </Routes>,
    '/p/x/settings/prompts',
  )
  const select = screen.getByRole('combobox', { name: 'Settings section' })
  expect(select).toHaveValue('prompts')
  const groups = within(select).getAllByRole('group')
  expect(groups.map((group) => group.getAttribute('label'))).toEqual(['Project', 'Translation', 'App'])
  expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual([
    'Game and raw scripts',
    'Text box and parser',
    'Pipeline and runners',
    'Prompts',
    'Assistant',
    'Base style guide',
    'Host and access',
  ])
  await userEvent.selectOptions(select, 'assistant')
  expect(router.state.location.pathname).toBe('/p/x/settings/assistant')
  expect(select).toHaveValue('assistant')
})

test('the section select follows a route with a trailing slash', () => {
  renderWithDataRouter(
    <Routes>
      <Route path="/p/:slug/settings/*" element={<SettingsNav slug="x" counts={{}} />} />
    </Routes>,
    '/p/x/settings/prompts/',
  )
  expect(screen.getByRole('combobox', { name: 'Settings section' })).toHaveValue('prompts')
})
