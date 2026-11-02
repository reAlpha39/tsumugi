import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { ReactNode } from 'react'
import { EngineContext, HostActionsContext } from '../../context'
import { GetScriptsSection, ReimportSection } from './GamePage'

/** The parser card and the raw-scripts card are the two settings places whose copy is engine-dependent. The pages
 * themselves need a router and the settings loader, so the card is what is exercised here. */
function withEngine(engine: string, hostActions: boolean, ui: ReactNode) {
  return render(
    <EngineContext.Provider value={engine}>
      <HostActionsContext.Provider value={hostActions}>{ui}</HostActionsContext.Provider>
    </EngineContext.Provider>,
  )
}

describe('engine-aware settings copy', () => {
  it('gives a bgi project the import button in the card named for the job', () => {
    // reading the archives IS the import for BGI, so the one button belongs here, not under "Re-import"
    withEngine('bgi', true, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(screen.getByRole('button', { name: /import raw scripts/i })).toBeInTheDocument()
    expect(screen.getByText(/read straight out of its archives/i)).toBeInTheDocument()
    expect(screen.queryByText(/For encrypted games/i)).not.toBeInTheDocument()
  })

  it('hides the separate Re-import card for bgi, so the button is not offered twice', () => {
    const { container } = withEngine('bgi', true, <ReimportSection slug="s" onImported={() => {}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('keeps the Re-import card for kirikiri', () => {
    withEngine('kirikiri', true, <ReimportSection slug="s" onImported={() => {}} />)
    expect(screen.getByRole('button', { name: /import raw scripts/i })).toBeInTheDocument()
  })

  it('tells a bgi project on a LAN device the same thing, not that it is host-only', () => {
    // nothing in a BGI import needs the host, so the host-only note would be wrong here
    withEngine('bgi', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(screen.getByText(/read straight out of its archives/i)).toBeInTheDocument()
    expect(screen.queryByText(/works only on the machine that runs the server/i)).not.toBeInTheDocument()
  })

  it('still shows the Kirikiri ways to a kirikiri project', () => {
    withEngine('kirikiri', true, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(screen.getByText(/For encrypted games/i)).toBeInTheDocument()
  })

  it('still keeps the Kirikiri ways behind the host switch on a LAN device', () => {
    withEngine('kirikiri', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(screen.getByText(/works only on the machine that runs the server/i)).toBeInTheDocument()
  })
})
