import { act, screen } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { renderWithDataRouter } from '../../test/dataRouter'
import { settingsRoute } from './settingsRoute'

function Where() {
  const { pathname, search } = useLocation()
  return <div data-testid="where">{pathname + search}</div>
}

beforeEach(() => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])
})

function renderAt(entries: string | string[]) {
  const list = typeof entries === 'string' ? [entries] : entries
  const { router } = renderWithDataRouter(
    <Routes>
      <Route path="/p/:slug">{settingsRoute}</Route>
      <Route path="/p/:slug/reference" element={<Where />} />
      <Route path="/p/:slug/overview" element={<div>Overview</div>} />
    </Routes>,
    list,
    list.length - 1,
  )
  return router
}

test.each([
  ['glossary', '/p/dc5/reference'],
  ['characters', '/p/dc5/reference?tab=characters'],
  ['speakers', '/p/dc5/reference?tab=characters&filter=unnamed'],
  ['style-guide', '/p/dc5/reference?tab=style-guide'],
])('/settings/%s lands on %s', async (section, where) => {
  renderAt(`/p/dc5/settings/${section}`)
  expect(await screen.findByTestId('where')).toHaveTextContent(where)
})

test('the redirect replaces the old entry, so Back goes to the page before it', async () => {
  const router = renderAt(['/p/dc5/overview', '/p/dc5/settings/glossary'])
  await screen.findByTestId('where')
  expect(router.state.historyAction).toBe('REPLACE')
  await act(() => router.navigate(-1))
  expect(router.state.location.pathname).toBe('/p/dc5/overview')
})

test('another project keeps its own slug', async () => {
  renderAt('/p/other/settings/speakers')
  expect(await screen.findByTestId('where')).toHaveTextContent('/p/other/reference?tab=characters&filter=unnamed')
})
