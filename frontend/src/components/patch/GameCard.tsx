import { Info } from 'lucide-react'
import { useContext } from 'react'
import { Link } from 'react-router'
import { EngineContext, HostActionsContext, IsHostContext } from '../../context'
import type { Readiness } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { Card } from '../common/Card'
import { Pill, type PillTone } from '../common/Pill'
import { primaryButton, quietButton, secondaryButton } from '../common/buttons'
import { LAN_HINT } from '../common/hostActions'
import { ENGINE_LABELS } from '../projects/projectList'
import { FailureBox } from './FailureBox'
import type { PatchFailure } from './failures'
import type { Step } from './nextStep'

const HOST_ONLY = 'host only'

const STATE_PILLS: Record<Readiness['install']['state'], [PillTone, string]> = {
  none: ['neutral', 'Not installed'],
  installed: ['moss', 'Installed'],
  older: ['ochre', 'Older build'],
}

interface Props {
  slug: string
  readiness: Readiness
  /** The failure of the last Install, Uninstall or Launch; only an Install one changes the pill. */
  failure: (PatchFailure & { action: string }) | null
  busy: boolean
  filled: Step | null
  onInstall: () => unknown
  onUninstall: () => unknown
  onLaunch: () => unknown
}

/** Install and uninstall follow the host-actions switch; Launch opens the game on the host, so only the host sees it. */
export function GameCard({ slug, readiness, failure, busy, filled, onInstall, onUninstall, onLaunch }: Props) {
  const engine = useContext(EngineContext)
  const isHost = useContext(IsHostContext)
  const hostActions = useContext(HostActionsContext)
  const { build, install } = readiness
  const [tone, state] = failure?.action === 'install' ? (['crimson', 'Install failed'] as const) : STATE_PILLS[install.state]
  const gate = (allowed = true) => ({ disabled: !hostActions || !allowed || busy, title: hostActions ? undefined : HOST_ONLY })
  const look = (step: Step) => (filled === step ? primaryButton : secondaryButton)
  return (
    <Card as="section" aria-labelledby="patch-game" className="flex min-w-0 flex-col gap-4 px-5 py-[18px]">
      <div className="flex flex-wrap items-center gap-2.5">
        <h3 id="patch-game" className="text-[18px] font-semibold leading-[26px]">
          Game
        </h3>
        <span role="status" className="ml-auto">
          <Pill tone={tone}>{state}</Pill>
        </span>
      </div>
      <dl className="grid grid-cols-[110px_minmax(0,1fr)] gap-x-3 gap-y-1.5 [overflow-wrap:anywhere]">
        <dt className="text-muted">Folder</dt>
        <dd>{install.folder}</dd>
        <dt className="text-muted">Executable</dt>
        <dd>
          {install.exe ? (
            install.exe.split(/[/\\]/).pop()
          ) : (
            <Link to={`/p/${slug}/settings/game`} className="text-indigo underline">
              Not set
            </Link>
          )}
        </dd>
        <dt className="text-muted">Engine</dt>
        <dd>{ENGINE_LABELS[engine] ?? engine}</dd>
        <dt className="text-muted">Installed as</dt>
        <dd>{install.name ?? '–'}</dd>
      </dl>
      <div className="mt-auto flex flex-col gap-4">
        {!hostActions && (
          <div role="note" className="flex gap-2 rounded-control border border-rule bg-paper px-3 py-2.5 text-muted">
            <Info size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
            <p>Install and uninstall work only on the machine that runs the server. {LAN_HINT}</p>
          </div>
        )}
        {failure && <FailureBox failure={failure} />}
        <div className="flex flex-wrap gap-2">
          <BusyButton className={look('install')} {...gate(build.installable)} onClick={onInstall}>
            Install
          </BusyButton>
          {isHost && (
            <BusyButton className={look('launch')} disabled={!install.exe || busy} onClick={onLaunch}>
              Launch
            </BusyButton>
          )}
          {install.removable && (
            <BusyButton className={quietButton} {...gate()} onClick={onUninstall}>
              Uninstall
            </BusyButton>
          )}
        </div>
      </div>
    </Card>
  )
}
