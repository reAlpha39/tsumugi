import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { job, project } from '../../test/factories'
import { AssistantProvider } from '../assistant/AssistantProvider'
import type { ChatState } from '../../types'
import { NAV_COLLAPSED_KEY, NAV_REFERENCE_KEY, NavRail } from './NavRail'

async function renderRail(ui: ReactElement) {
  let res: ReturnType<typeof render>
  await act(async () => {
    res = render(ui)
  })
  return res!
}

describe('NavRail', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
  })

  test('nav rail shows needs-you count and marks active item', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/triage']}>
        <NavRail slug="s" project={project({ needs_you: 29 })} />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: /triage/i })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByText('29')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Triage\s*29$/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /spot-check/i })).toHaveAttribute('href', '/p/s/spot-check')
  })

  test('a count over 99 shows 99+ in compact and the full count in the name', async () => {
    await renderRail(<MemoryRouter><NavRail slug="s" project={project({ needs_you: 1026 })} /></MemoryRouter>)
    expect(screen.getByText('99+')).toHaveClass('wide:hidden')
    expect(screen.getByText('1026')).toHaveClass('sr-only', 'wide:not-sr-only')
    expect(screen.getByRole('link', { name: /^Triage\s*1026$/ })).toBeInTheDocument()
  })

  test('compact rail keeps named and titled navigation items', async () => {
    localStorage.setItem(NAV_COLLAPSED_KEY, 'true')
    await renderRail(<MemoryRouter><NavRail slug="s" project={project({ needs_you: 29 })} /></MemoryRouter>)
    for (const label of ['Overview', 'Pipeline', 'Triage', 'Spot-check', 'Reference', 'Scripts', 'Patch', 'Logs', 'Settings', 'All projects']) {
      const link = screen.getByRole('link', { name: new RegExp(`^${label}(\\s*\\d+)?$`) })
      // Reference's tooltip would lie over its menu.
      if (label === 'Reference') expect(link).not.toHaveAttribute('title')
      else expect(link).toHaveAttribute('title', label)
      expect(screen.getByText(label)).toHaveClass('sr-only', 'wide:not-sr-only')
    }
    expect(screen.queryByRole('heading')).toBeNull() // the page's own title is the heading
    expect(screen.getByText('Sample', { selector: 'nav > div > p' })).toHaveClass('hidden', 'wide:block')
    expect(screen.getByText('29')).toBeInTheDocument()
  })

  test.each([
    ['/p/s/overview', 'Overview · Sample'],
    ['/p/s/lines', 'Scripts · Sample'],
    ['/p/s/logs', 'Logs · Sample'],
    ['/p/s/settings/runners', 'Settings · Sample'],
  ])('at %s the browser tab says %s', async (path, title) => {
    await renderRail(<MemoryRouter initialEntries={[path]}><NavRail slug="s" project={project()} /></MemoryRouter>)
    expect(document.title).toBe(title)
  })

  test('an idle project is read again when the shell shows a new last run, not on a timer', async () => {
    vi.useFakeTimers()
    try {
      const spy = vi.spyOn(api, 'getLatestJob').mockResolvedValueOnce(job({ status: 'done' })).mockResolvedValue(job({ status: 'running' }))
      const done = project({}, { last_run: { id: 1, status: 'done', created_at: '2026-11-25T00:00:00Z', finished_at: '2026-11-25T00:10:00Z' } })
      const { rerender } = await renderRail(<MemoryRouter><NavRail slug="s" project={done} /></MemoryRouter>)
      await act(async () => { vi.advanceTimersByTime(30_000) })
      expect(spy).toHaveBeenCalledTimes(1)

      const running = project({}, { last_run: { id: 2, status: 'running', created_at: '2026-11-25T01:00:00Z', finished_at: null } })
      await act(async () => { rerender(<MemoryRouter><NavRail slug="s" project={running} /></MemoryRouter>) })
      expect(spy).toHaveBeenCalledTimes(2)
      expect(screen.getByRole('img', { name: /running/i })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  test('the nav lists Overview first and links it to /overview', async () => {
    await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
    const first = screen.getAllByRole('link')[0]
    expect(first).toHaveTextContent('Overview')
    expect(first).toHaveAttribute('href', '/p/s/overview')
  })

  test('running mark is inside the Pipeline link', async () => {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'running' }))
    await renderRail(<MemoryRouter initialEntries={['/p/s/pipeline']}><NavRail slug="s" project={project()} /></MemoryRouter>)
    expect(screen.getByRole('link', { name: /^Pipeline/ })).toContainElement(await screen.findByLabelText('Run running'))
  })

  test('quota card appears on a non-Pipeline project page', async () => {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({
      status: 'running',
      quota: { runner: 'agy-gemini-medium', resets_at: '2099-11-07T07:32:00Z', fallback: 'deepseek-4-1-1017', decided: null },
    }))
    await renderRail(<MemoryRouter initialEntries={['/p/s/triage']}><NavRail slug="s" project={project()} /></MemoryRouter>)
    expect(await screen.findByRole('status')).toHaveTextContent(/agy-gemini-medium has reached its quota/)
  })

  test('subtitle is gone', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project({ needs_you: 0 })} />
      </MemoryRouter>,
    )
    expect(screen.queryByText(/Kirikiri|[\d,]+ lines/)).toBeNull()
  })

  const waiting = { glossary: 4, characters: 2, style_guide: 0, audit: 7 }
  const rail = (path: string) =>
    renderRail(
      <MemoryRouter initialEntries={[path]}>
        <NavRail slug="s" project={{ ...project({ needs_you: 0 }), reference_waiting: waiting }} />
      </MemoryRouter>,
    )

  test('each Reference page shows its own count and Reference shows none', async () => {
    await rail('/p/s/lines')
    const pages = within(screen.getByRole('group', { name: 'Reference pages' }))
    expect(pages.getAllByRole('link')).toHaveLength(5)
    for (const name of [/^Glossary\s*4$/, /^Characters\s*2$/, /^Style guide$/, /^Audit\s*7$/, /^Routes$/]) {
      expect(pages.getByRole('link', { name })).toBeInTheDocument()
    }
    expect(screen.getByRole('link', { name: 'Reference' })).toBeInTheDocument()
  })

  test.each([
    ['/p/s/reference', 'Reference'],
    ['/p/s/reference?tab=glossary', 'Glossary'],
    ['/p/s/reference?item=e5', 'Glossary'],
    ['/p/s/reference?tab=routes', 'Routes'],
    ['/p/s/lines', 'Scripts'],
    ['/p/s/lines?filter=waiting&item=e1', 'Scripts'],
  ])('at %s only %s is current', async (path, label) => {
    await rail(path)
    const current = screen.getAllByRole('link').filter((link) => link.getAttribute('aria-current') === 'page')
    expect(current.map((link) => link.getAttribute('title'))).toEqual([label])
    expect(document.title).toBe(`${label} · Sample`)
  })

  test('the current item is brought into view once, not on every render', async () => {
    const shown: string[] = []
    Element.prototype.scrollIntoView = function (this: Element) { shown.push(this.getAttribute('title') ?? '') }
    try {
      const ui = (needs_you: number) => <MemoryRouter initialEntries={['/p/s/reference?tab=routes']}><NavRail slug="s" project={project({ needs_you })} /></MemoryRouter>
      const { rerender } = await renderRail(ui(1))
      expect(shown).toEqual(['Routes'])
      await act(async () => { rerender(ui(2)) })
      expect(shown).toEqual(['Routes']) // a second call would undo the reader's own scrolling
      await userEvent.click(screen.getByRole('link', { name: 'Logs' }))
      expect(shown).toEqual(['Routes', 'Logs'])
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })

  test('count pill is absent when needs_you is 0 and present with 29', async () => {
    const { unmount } = await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project({ needs_you: 0 })} />
      </MemoryRouter>,
    )
    expect(screen.queryByText('0')).toBeNull()
    unmount()

    await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project({ needs_you: 29 })} />
      </MemoryRouter>,
    )
    expect(screen.getByText('29')).toBeInTheDocument()
  })

  test('order of links is Overview, Pipeline, Triage, Spot-check, Reference and its five pages, Scripts, Patch, Logs, Settings, then All projects', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project({ needs_you: 0 })} />
      </MemoryRouter>,
    )
    const links = screen.getAllByRole('link')
    expect(links.map((link) => link.textContent?.trim())).toEqual([
      'Overview',
      'Pipeline',
      'Triage',
      'Spot-check',
      'Reference',
      'Glossary',
      'Characters',
      'Style guide',
      'Audit',
      'Routes',
      'Scripts',
      'Patch',
      'Logs',
      'Settings',
      'All projects',
    ])
    for (const [label, tab] of [['Glossary', 'glossary'], ['Characters', 'characters'], ['Style guide', 'style-guide'], ['Audit', 'audit'], ['Routes', 'routes']]) {
      const link = screen.getByRole('link', { name: label })
      expect(link).toHaveAttribute('title', label)
      expect(link).toHaveAttribute('href', `/p/s/reference?tab=${tab}`)
    }
  })

  test('has a Reference link to /p/s/reference', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/reference']}>
        <NavRail slug="s" project={project({ needs_you: 0 })} />
      </MemoryRouter>,
    )
    const setupLink = screen.getByRole('link', { name: 'Reference' })
    expect(setupLink).toHaveAttribute('href', '/p/s/reference')
    expect(setupLink).toHaveAttribute('aria-current', 'page')
  })

  test('the Logs link has href /p/s/logs and active styling on /p/s/logs', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/logs']}>
        <NavRail slug="s" project={project({ needs_you: 0 })} />
      </MemoryRouter>,
    )
    const logsLink = screen.getByRole('link', { name: 'Logs' })
    expect(logsLink).toHaveAttribute('href', '/p/s/logs')
    expect(logsLink).toHaveAttribute('aria-current', 'page')
    expect(logsLink.className).toContain('bg-indigo-tint')
  })

  test('active link has bg-indigo-tint and no left-border class', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/triage']}>
        <NavRail slug="s" project={project({ needs_you: 0 })} />
      </MemoryRouter>,
    )
    const activeLink = screen.getByRole('link', { name: /triage/i })
    expect(activeLink.className).toContain('bg-indigo-tint')
    expect(activeLink.className).not.toMatch(/border-l/)
  })

  test('with getLatestJob resolving a running job and route /p/s/lines, progressbar is found', async () => {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(
      job({
        status: 'running',
        stage: 'draft',
        stats: { lines_processed: 10, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
        files: [{ file_id: 1, path: 'a.ks', total: 100, processed: 10 }],
      }),
    )
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project()} />
      </MemoryRouter>,
    )
    expect(await screen.findByRole('progressbar', { name: 'Run progress' })).toBeInTheDocument()
  })

  test('on route /p/s/run, progressbar is not shown', async () => {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(
      job({
        status: 'running',
        stage: 'draft',
        stats: { lines_processed: 10, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
        files: [{ file_id: 1, path: 'a.ks', total: 100, processed: 10 }],
      }),
    )
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/pipeline']}>
        <NavRail slug="s" project={project()} />
      </MemoryRouter>,
    )
    expect(screen.queryByRole('progressbar', { name: 'Run progress' })).toBeNull()
  })

  test('with job done, progressbar is not shown', async () => {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'done' }))
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project()} />
      </MemoryRouter>,
    )
    expect(screen.queryByRole('progressbar', { name: 'Run progress' })).toBeNull()
  })

  test('AGY usage opens above Settings on a non-Pipeline page', async () => {
    vi.spyOn(api, 'getAgyUsage').mockResolvedValue({ groups: [], checked_at: null, stale: false, error: 'AGY is not configured.' })
    await renderRail(<MemoryRouter initialEntries={['/p/s/lines']}><NavRail slug="s" project={project()} /></MemoryRouter>)
    const usage = screen.getByRole('button', { name: 'Usage' })
    expect(usage).toHaveAttribute('title', 'Usage')
    expect(screen.getByText('Usage')).toHaveClass('sr-only', 'wide:not-sr-only')
    expect(usage.compareDocumentPosition(screen.getByRole('link', { name: 'Settings' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    await userEvent.click(usage)
    expect(screen.getByRole('dialog', { name: 'Usage' })).toHaveTextContent('Server account · all projects')
  })

  test('theme switch is present', async () => {
    await renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <NavRail slug="s" project={project()} />
      </MemoryRouter>,
    )
    expect(screen.getByRole('group', { name: 'Theme' })).toBeInTheDocument()
  })
})

describe('NavRail assistant item', () => {
  const chat = (over: Partial<ChatState> = {}): ChatState => ({
    messages: [], turn: { running: false }, card: null, mode: 'approval', runner: { name: 'r', ok: true },
    limits: { max_tool_calls: 10 }, last_id: null, ...over,
  })
  const rail = (state: ChatState) => {
    vi.spyOn(api, 'getChat').mockResolvedValue(state)
    return renderRail(
      <MemoryRouter initialEntries={['/p/s/lines']}>
        <AssistantProvider slug="s">
          <NavRail slug="s" project={project({ needs_you: 0 })} />
        </AssistantProvider>
      </MemoryRouter>,
    )
  }
  beforeEach(() => localStorage.clear())

  test('nav item is hidden without a runner and toggles the panel', async () => {
    const { unmount } = await rail(chat({ runner: { name: null, ok: false } }))
    expect(screen.queryByRole('button', { name: /assistant/i })).toBeNull()
    unmount()
    await rail(chat())
    const item = screen.getByRole('button', { name: /assistant/i })
    expect(item).toHaveAttribute('title', 'Assistant')
    expect(screen.getByText('Assistant')).toHaveClass('sr-only', 'wide:not-sr-only')
    expect(item).toHaveAttribute('aria-pressed', 'false')
    await userEvent.click(item)
    expect(item).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(item)
    expect(item).toHaveAttribute('aria-pressed', 'false')
  })

  // The names of the links and buttons below Logs, in the order they stand.
  const namesBelowLogs = (nav: HTMLElement) => {
    const names = [...nav.querySelectorAll('a, button')].map((e) => e.getAttribute('aria-label') ?? e.textContent)
    return names.slice(names.indexOf('Logs') + 1)
  }

  test('nav item is a button right above Usage, outside the list of pages', async () => {
    await rail(chat())
    const assistant = screen.getByRole('button', { name: 'Assistant' })
    expect(namesBelowLogs(screen.getByRole('navigation', { name: 'Project' })).slice(0, 4)).toEqual(['Assistant', 'Usage', 'Settings', 'All projects'])
    expect(screen.getByRole('link', { name: 'Logs' }).parentElement).not.toContainElement(assistant)
  })

  test('nav item shows the running dot and the waiting dot', async () => {
    const { unmount } = await rail(chat({ turn: { running: true } }))
    expect(screen.getByLabelText('Turn running')).toBeInTheDocument()
    expect(screen.queryByLabelText('Waiting for you')).toBeNull()
    unmount()
    const waiting = { id: 2, role: 'card', kind: 'text', text: null, tool_calls: null, card: null, context: null, summary: null, ok: null, tool: null, label: null, tokens_in: null, tokens_out: null, cost: null, model: null, created_at: '' } as const
    await rail(chat({ card: waiting }))
    expect(screen.getByLabelText('Waiting for you')).toBeInTheDocument()
    expect(screen.queryByLabelText('Turn running')).toBeNull()
  })

  describe('on a phone', () => {
    beforeEach(() => {
      // jsdom has no showModal; open the dialog the way the browser would.
      HTMLDialogElement.prototype.showModal = vi.fn(function (this: HTMLDialogElement) { this.open = true })
      HTMLDialogElement.prototype.close = vi.fn(function (this: HTMLDialogElement) {
        this.open = false
        this.dispatchEvent(new Event('close'))
      })
    })

    test('the menu button opens the navigation dialog with every nav item', async () => {
      await renderRail(<MemoryRouter><NavRail slug="s" project={project({ needs_you: 3 })} /></MemoryRouter>)
      expect(screen.queryByRole('dialog', { name: 'Project navigation' })).not.toBeInTheDocument()
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      const drawer = screen.getByRole('dialog', { name: 'Project navigation' })
      for (const label of ['Overview', 'Pipeline', 'Triage', 'Spot-check', 'Reference', 'Scripts', 'Patch', 'Logs', 'Settings', 'All projects']) {
        expect(within(drawer).getByRole('link', { name: new RegExp(`^${label}(\\s*\\d+)?$`) })).toBeInTheDocument()
      }
    })

    test('the dialog has Assistant right above Usage, outside the list of pages', async () => {
      await rail(chat())
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      const drawer = screen.getByRole('dialog', { name: 'Project navigation' })
      expect(namesBelowLogs(drawer).slice(0, 4)).toEqual(['Assistant', 'Usage', 'Settings', 'All projects'])
      expect(within(drawer).getByRole('navigation')).not.toContainElement(within(drawer).getByRole('button', { name: 'Assistant' }))
    })

    test('choosing an item closes the dialog', async () => {
      await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      await userEvent.click(within(screen.getByRole('dialog', { name: 'Project navigation' })).getByRole('link', { name: 'Logs' }))
      expect(screen.queryByRole('dialog', { name: 'Project navigation' })).not.toBeInTheDocument()
    })

    test('the Triage count shows in the dialog', async () => {
      await renderRail(<MemoryRouter><NavRail slug="s" project={project({ needs_you: 1026 })} /></MemoryRouter>)
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      expect(within(screen.getByRole('dialog', { name: 'Project navigation' })).getByRole('link', { name: /^Triage\s*1026$/ })).toBeInTheDocument()
    })

    test('the dialog lists the five Reference pages with counts and closes on one', async () => {
      await renderRail(<MemoryRouter><NavRail slug="s" project={{ ...project(), reference_waiting: { glossary: 4, characters: 2, style_guide: 0, audit: 7 } }} /></MemoryRouter>)
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      const drawer = within(screen.getByRole('dialog', { name: 'Project navigation' }))
      const pages = within(drawer.getByRole('group', { name: 'Reference pages' }))
      expect(pages.getAllByRole('link').map((link) => link.textContent)).toEqual(['Glossary4', 'Characters2', 'Style guide', 'Audit7', 'Routes'])
      await userEvent.click(pages.getByRole('link', { name: 'Routes' }))
      expect(screen.queryByRole('dialog', { name: 'Project navigation' })).not.toBeInTheDocument()
    })

    test('the open dialog brings the current item into view', async () => {
      const shown: [string | null, boolean][] = []
      Element.prototype.scrollIntoView = function (this: Element) {
        shown.push([this.getAttribute('aria-current'), this.closest('dialog')?.open ?? false])
      }
      try {
        await renderRail(<MemoryRouter initialEntries={['/p/s/reference?tab=routes']}><NavRail slug="s" project={project()} /></MemoryRouter>)
        await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
        expect(shown).toContainEqual(['page', true])
        // Without this Chromium focuses the scrolling list itself once it is long enough to scroll.
        expect(within(screen.getByRole('dialog', { name: 'Project navigation' })).getByRole('link', { name: 'Routes' })).toHaveFocus()
      } finally {
        delete (Element.prototype as Partial<Element>).scrollIntoView
      }
    })

    test('the arrow of the drawer folds the pages and leaves the dialog open', async () => {
      await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      const drawer = screen.getByRole('dialog', { name: 'Project navigation' })
      const arrow = within(drawer).getByRole('button', { name: 'Reference pages' })
      expect(arrow).toHaveAttribute('title', 'Hide Reference pages')
      await userEvent.click(arrow)
      expect(drawer).toBeInTheDocument()
      expect(arrow).toHaveAttribute('aria-expanded', 'false')
      expect(arrow).toHaveAttribute('title', 'Show Reference pages')
      expect(screen.queryByRole('group', { name: 'Reference pages' })).toBeNull() // the sidebar's too: one state
    })

    test('folded on a page, the drawer opens with the focus on Reference', async () => {
      localStorage.setItem(NAV_REFERENCE_KEY, 'true')
      await renderRail(<MemoryRouter initialEntries={['/p/s/reference?tab=routes']}><NavRail slug="s" project={project()} /></MemoryRouter>)
      await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
      const link = within(screen.getByRole('dialog', { name: 'Project navigation' })).getByRole('link', { name: /^Reference/ })
      expect(link).toHaveAttribute('aria-current', 'true')
      expect(link).toHaveClass('bg-indigo-tint')
      expect(link).toHaveFocus()
    })

    test('the top bar names the project and the rail hides on a phone', async () => {
      await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
      expect(screen.getByRole('navigation', { name: 'Project' })).toHaveClass('max-[720px]:hidden')
      expect(screen.getByRole('button', { name: 'Open navigation' }).closest('header')).toHaveClass('hidden', 'max-[720px]:flex')
    })
  })
})

describe('NavRail collapse', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
  })

  test('the toggle collapses the rail and remembers it', async () => {
    const { unmount } = await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
    const nav = screen.getByRole('navigation', { name: 'Project' })
    expect(nav).not.toHaveAttribute('data-rail-collapsed')
    await userEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
    expect(nav).toHaveAttribute('data-rail-collapsed')
    expect(localStorage.getItem(NAV_COLLAPSED_KEY)).toBe('true')
    unmount()
    await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
    expect(screen.getByRole('navigation', { name: 'Project' })).toHaveAttribute('data-rail-collapsed')
    await userEvent.click(screen.getByRole('button', { name: 'Expand sidebar' }))
    expect(screen.getByRole('navigation', { name: 'Project' })).not.toHaveAttribute('data-rail-collapsed')
    expect(localStorage.getItem(NAV_COLLAPSED_KEY)).not.toBe('true')
  })

  test('the toggle shows only at xl and carries its name as a tooltip', async () => {
    await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
    const toggle = screen.getByRole('button', { name: 'Collapse sidebar' })
    expect(toggle.parentElement).toHaveClass('hidden', 'xl:block') // itemClass is flex, so the wrapper carries the breakpoint
    expect(toggle).toHaveAttribute('title', 'Collapse sidebar')
  })

  test('a storage that throws leaves the rail expanded and the toggle working', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => { throw new Error('blocked') })
    await renderRail(<MemoryRouter><NavRail slug="s" project={project()} /></MemoryRouter>)
    const nav = screen.getByRole('navigation', { name: 'Project' })
    expect(nav).not.toHaveAttribute('data-rail-collapsed')
    await userEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
    expect(nav).toHaveAttribute('data-rail-collapsed')
  })
})

describe('the Reference group', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null))
  })

  const WAITS = { glossary: 4, characters: 2, style_guide: 0, audit: 7 }
  const show = (path: string) => renderRail(<MemoryRouter initialEntries={[path]}><NavRail slug="s" project={{ ...project(), reference_waiting: WAITS }} /></MemoryRouter>)
  const arrow = () => screen.getByRole('button', { name: 'Reference pages' })
  const marks = () => screen.getAllByRole('link').filter((a) => a.hasAttribute('aria-current')).map((a) => [a.textContent, a.getAttribute('aria-current')])

  test('the arrow folds the pages away, shows their sum, and remembers it', async () => {
    const { unmount } = await show('/p/s/lines')
    expect(arrow()).toHaveAttribute('aria-expanded', 'true')
    expect(arrow()).toHaveAttribute('title', 'Hide Reference pages')
    expect(screen.getByRole('link', { name: 'Reference' })).toBeInTheDocument() // no number while its pages show theirs
    await userEvent.click(arrow())
    expect(arrow()).toHaveAttribute('aria-expanded', 'false')
    expect(arrow()).toHaveAttribute('title', 'Show Reference pages')
    expect(screen.queryByRole('link', { name: /^Glossary/ })).toBeNull()
    expect(screen.getByRole('link', { name: /^Reference\s*13$/ })).toBeInTheDocument()
    expect(localStorage.getItem(NAV_REFERENCE_KEY)).toBe('true')
    unmount()
    await show('/p/s/reference?tab=glossary') // opening a page does not unfold it
    expect(screen.queryByRole('group', { name: 'Reference pages' })).toBeNull()
    await userEvent.click(arrow())
    expect(screen.getByRole('group', { name: 'Reference pages' })).toBeInTheDocument()
    expect(localStorage.getItem(NAV_REFERENCE_KEY)).toBeNull()
  })

  test.each([
    ['/p/s/reference', false, [['Reference', 'page']]],
    ['/p/s/reference?tab=routes', false, [['Routes', 'page']]],
    ['/p/s/reference', true, [['Reference13', 'page']]],
    ['/p/s/reference?tab=routes', true, [['Reference13', 'true']]],
  ])('at %s, folded %s, one item is marked', async (path, folded, expected) => {
    if (folded) localStorage.setItem(NAV_REFERENCE_KEY, 'true')
    await show(path)
    expect(marks()).toEqual(expected)
  })

  test('folding on a page keeps the page and the name in the browser tab', async () => {
    await show('/p/s/reference?tab=routes')
    await userEvent.click(arrow())
    expect(document.title).toBe('Routes · Sample')
    expect(marks()).toEqual([['Reference13', 'true']])
    expect(screen.getByRole('link', { name: /^Reference/ })).toHaveClass('bg-indigo-tint')
  })

  test('folding brings Reference into view, and so does starting folded', async () => {
    const shown: string[] = []
    Element.prototype.scrollIntoView = function (this: Element) { shown.push(this.getAttribute('title') ?? '') }
    try {
      const { unmount } = await show('/p/s/reference?tab=routes')
      await userEvent.click(arrow())
      expect(shown).toEqual(['Routes', 'Reference'])
      unmount()
      shown.length = 0
      await show('/p/s/reference?tab=routes')
      expect(shown).toEqual(['Reference'])
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })

  const iconsOnly = [
    ['collapsed', () => localStorage.setItem(NAV_COLLAPSED_KEY, 'true')],
    ['below the wide breakpoint', () => vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: () => {}, removeEventListener: () => {} }))],
  ] as const

  test.each(iconsOnly)('with icons only (%s) there is one Reference icon with the sum and no arrow', async (_, narrow) => {
    narrow()
    await show('/p/s/reference?tab=audit')
    expect(screen.queryByRole('button', { name: 'Reference pages' })).toBeNull()
    expect(screen.queryByRole('link', { name: /^Audit/ })).toBeNull()
    expect(marks()).toEqual([['Reference13', 'true']])
    expect(screen.getByRole('link', { name: /^Reference/ })).toHaveAttribute('aria-expanded', 'false')
  })

  test('a window that becomes narrow turns the arrow and pages into the one icon', async () => {
    let matches = true
    const listeners = new Set<() => void>()
    vi.stubGlobal('matchMedia', () => ({
      get matches() { return matches },
      addEventListener: (_: string, listener: () => void) => listeners.add(listener),
      removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
    }))
    await show('/p/s/lines')
    expect(screen.getByRole('group', { name: 'Reference pages' })).toBeInTheDocument()
    await act(async () => {
      matches = false
      listeners.forEach((listener) => listener())
    })
    expect(screen.queryByRole('group', { name: 'Reference pages' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Reference pages' })).toBeNull()
  })

  const scrolls = async (path: string, act_: () => Promise<void>) => {
    let calls = 0
    Element.prototype.scrollIntoView = () => { calls += 1 }
    try {
      await show(path)
      expect(calls).toBe(1)
      await act_()
      return calls
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  }

  test('folding on a page outside Reference does not scroll the list', async () => {
    expect(await scrolls('/p/s/lines', () => userEvent.click(arrow()))).toBe(1)
  })

  test('collapsing the sidebar on a Reference page scrolls to its icon', async () => {
    expect(await scrolls('/p/s/reference?tab=routes', () => userEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' })))).toBe(2)
  })

  test('a storage that throws still folds', async () => {
    const blocked = () => { throw new Error('blocked') }
    const spies = (['getItem', 'setItem', 'removeItem'] as const).map((name) => vi.spyOn(Storage.prototype, name).mockImplementation(blocked))
    try {
      await show('/p/s/lines')
      await userEvent.click(arrow())
      expect(screen.queryByRole('group', { name: 'Reference pages' })).toBeNull()
    } finally {
      spies.forEach((spy) => spy.mockRestore())
    }
  })
})
