import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import { HostSettingsPage } from '../../pages/HostSettingsPage'
import { NewProjectPage } from '../../pages/NewProjectPage'
import { ProjectsPage } from '../../pages/ProjectsPage'
import * as api from '../../services/api'

beforeEach(() => {
  document.title = 'Game Translator'
  vi.spyOn(api, 'listProjects').mockResolvedValue([])
  vi.spyOn(api, 'getSettings').mockReturnValue(new Promise(() => {}))
})

test.each([
  ['Projects', ProjectsPage],
  ['New project', NewProjectPage],
  ['Host and access', HostSettingsPage],
])('outside a project the browser tab says %s', async (name, Page) => {
  render(<MemoryRouter><Page /></MemoryRouter>)
  expect(await screen.findByRole('heading', { level: 1, name })).toBeInTheDocument()
  expect(document.title).toBe(`${name} · Game Translator`)
})
