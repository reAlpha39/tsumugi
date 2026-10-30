import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { renderWithDataRouter } from '../../test/dataRouter'
import { SettingsNav } from './SettingsNav'
import { SECTION_GROUPS } from './sections'

test('the section select groups all sections, shows counts, and follows the route', async () => {
  const { router } = renderWithDataRouter(
    <Routes>
      <Route path="/p/:slug/settings/*" element={<SettingsNav slug="x" counts={{ characters: 3 }} />} />
    </Routes>,
    '/p/x/settings/characters',
  )
  const select = screen.getByRole('combobox', { name: 'Settings section' })
  expect(select).toHaveValue('characters')
  const groups = within(select).getAllByRole('group')
  expect(groups).toHaveLength(SECTION_GROUPS.length)
  SECTION_GROUPS.forEach((group, index) => {
    expect(groups[index]).toHaveAttribute('label', group.name)
    expect(within(groups[index]).getAllByRole('option').map((option) => [option.getAttribute('value'), option.textContent])).toEqual(
      group.items.map((item) => [item.id, item.id === 'characters' ? 'Characters (3)' : item.label]),
    )
  })
  await userEvent.selectOptions(select, 'glossary')
  expect(router.state.location.pathname).toBe('/p/x/settings/glossary')
  expect(select).toHaveValue('glossary')
})

test('the section select follows a route with a trailing slash', () => {
  renderWithDataRouter(
    <Routes>
      <Route path="/p/:slug/settings/*" element={<SettingsNav slug="x" counts={{}} />} />
    </Routes>,
    '/p/x/settings/glossary/',
  )
  expect(screen.getByRole('combobox', { name: 'Settings section' })).toHaveValue('glossary')
})
