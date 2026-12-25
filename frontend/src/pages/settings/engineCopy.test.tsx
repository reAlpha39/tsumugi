import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'
import { EngineContext, HostActionsContext } from '../../context'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { GameSection, GetScriptsSection, ReimportSection } from './GamePage'

/** The parser card and the raw-scripts card are the two settings places whose copy is engine-dependent. The pages
 * themselves need a router and the settings loader, so the card is what is exercised here. */
function withEngine(engine: string, hostActions: boolean, ui: ReactNode) {
  return render(
    <EngineContext.Provider value={engine}>
      <HostActionsContext.Provider value={hostActions}>{ui}</HostActionsContext.Provider>
    </EngineContext.Provider>,
  )
}

beforeEach(() => {
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
})

describe('engine-aware settings copy', () => {
  it('gives a bgi project Extract with bundled tools in the Get the raw scripts card', async () => {
    withEngine('bgi', true, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
    expect(screen.queryByText(/imported as soon as you have them/)).not.toBeInTheDocument()
    expect(screen.queryByText(/read straight out of its archives/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/For encrypted games/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /import raw scripts/i })).not.toBeInTheDocument()
  })

  it.each(['bgi', 'yuris'])('drops the Re-import card for %s, whose scripts only come from the extraction job', (engine) => {
    withEngine(engine, true, <ReimportSection slug="s" onImported={() => {}} />)
    expect(screen.queryByRole('heading', { name: 'Re-import' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /import raw scripts/i })).not.toBeInTheDocument()
  })

  it('gives a hibiki project Import raw scripts on a LAN device without host actions', async () => {
    withEngine('hibiki', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Import raw scripts' })).toBeInTheDocument()
    expect(screen.queryByText(/imported as soon as you have them/)).not.toBeInTheDocument()
    expect(screen.queryByText(/works only on the machine that runs the server/i)).not.toBeInTheDocument()
  })

  it('drops the Re-import card for hibiki, whose scripts come from the import job', () => {
    withEngine('hibiki', true, <ReimportSection slug="s" onImported={() => {}} />)
    expect(screen.queryByRole('heading', { name: 'Re-import' })).not.toBeInTheDocument()
  })

  it('tells a hibiki project the raw scripts folder is not used', () => {
    withEngine('hibiki', true, <GameSection project={{ ...project(), engine: 'hibiki' }} />)
    expect(screen.getByText('Not used for Hibiki: scripts are read directly from the game folder.')).toBeInTheDocument()
  })

  it('tells a catsystem2 project the raw scripts folder is not used', () => {
    withEngine('catsystem2', true, <GameSection project={{ ...project(), engine: 'catsystem2' }} />)
    expect(screen.getByText('Not used for CatSystem2: scripts are read directly from the game folder.')).toBeInTheDocument()
  })

  it('tells an nscripter2 project the raw scripts folder is not used', () => {
    withEngine('nscripter2', true, <GameSection project={{ ...project(), engine: 'nscripter2' }} />)
    expect(screen.getByText('Not used for NScripter2: scripts are read directly from the game folder.')).toBeInTheDocument()
  })

  it('tells a tyranoscript project the raw scripts folder is not used', () => {
    withEngine('tyranoscript', true, <GameSection project={{ ...project(), engine: 'tyranoscript' }} />)
    expect(screen.getByText('Not used for TyranoScript: scripts are read directly from the game folder.')).toBeInTheDocument()
  })

  it('keeps the Re-import card for kirikiri', () => {
    withEngine('kirikiri', true, <ReimportSection slug="s" onImported={() => {}} />)
    expect(screen.getByRole('button', { name: /import raw scripts/i })).toBeInTheDocument()
  })

  it('shows a bgi project the card on a LAN device without host actions', async () => {
    // nothing in a BGI extraction needs the host, so the host-only note would be wrong here
    withEngine('bgi', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
    expect(screen.queryByText(/works only on the machine that runs the server/i)).not.toBeInTheDocument()
  })

  it('gives a yu-ris project the card on a LAN device without host actions', async () => {
    withEngine('yuris', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
    expect(screen.queryByText(/imported as soon as you have them/)).not.toBeInTheDocument()
    expect(screen.queryByText(/works only on the machine that runs the server/i)).not.toBeInTheDocument()
  })

  it('gives a siglus project the card on a LAN device without host actions', async () => {
    withEngine('siglus', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Extract with bundled tools' })).toBeInTheDocument()
    expect(screen.queryByText(/imported as soon as you have them/)).not.toBeInTheDocument()
    expect(screen.queryByText(/works only on the machine that runs the server/i)).not.toBeInTheDocument()
  })

  it('still shows the Kirikiri ways to a kirikiri project', async () => {
    withEngine('kirikiri', true, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeInTheDocument()
    expect(screen.queryByText(/For encrypted games/i)).not.toBeInTheDocument()
  })

  it('still keeps the Kirikiri ways behind the host switch on a LAN device', () => {
    withEngine('kirikiri', false, <GetScriptsSection slug="s" onImported={() => {}} />)
    expect(screen.getByText(/works only on the machine that runs the server/i)).toBeInTheDocument()
  })
})
