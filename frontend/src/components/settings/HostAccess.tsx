import { useId, useState, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { putHostSettings, putLanHostActions, regenerateToken } from '../../services/api'
import type { HostSettings } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { NoticeBox } from '../common/NoticeBox'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { fieldLabel, input } from './fieldStyles'
import { PartCard } from './PartCard'
import { useBaseline, useReportDirty } from './useDirty'
import { showError } from '../common/toast'

const LOOPBACK = ['localhost', '127.0.0.1', '[::1]']

/** The login link for this server as it runs now: the address this page came from, not the saved settings. */
function tokenLink(token: string, savedPort: number): string {
  const hostname = LOOPBACK.includes(location.hostname) ? location.hostname : '127.0.0.1'
  return `http://${hostname}:${location.port || savedPort}/?token=${token}`
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className={fieldLabel}>{label}</span>
      {children}
    </label>
  )
}

/** Bind address, port, workspace, Locale Emulator and agy paths and the extra tools folder, plus the access token.
 * Shown to the host only. */
export function HostAccess({
  host,
  onDirtyChange,
  onWorkspaceChange,
}: {
  host: HostSettings
  onDirtyChange?: (dirty: boolean) => void
  onWorkspaceChange?: () => void
}) {
  const restartNote = useId()
  const [bindHost, setBindHost] = useState(host.bind_host)
  const [port, setPort] = useState(String(host.port))
  const [workspace, setWorkspace] = useState(host.workspace_root)
  const [emulator, setEmulator] = useState(host.locale_emulator_path ?? '')
  const [agy, setAgy] = useState(host.agy_path ?? '')
  const [codex, setCodex] = useState(host.codex_path ?? '')
  const [toolsDir, setToolsDir] = useState(host.user_tools_dir ?? '')
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [lanActions, setLanActions] = useState(host.lan_host_actions)

  const { dirty, markSaved } = useBaseline([bindHost, port, workspace, emulator, agy, codex, toolsDir])
  useReportDirty(dirty, onDirtyChange)

  const save = async () => {
    setSaved(false)
    const portNumber = Number(port)
    if (!Number.isInteger(portNumber) || portNumber < 1 || portNumber > 65535) {
      setSaveError('Port must be a whole number from 1 to 65535.')
      return
    }
    setSaveError(null)
    setBusy(true)
    try {
      const result = await putHostSettings({
        bind_host: bindHost,
        port: portNumber,
        workspace_root: workspace,
        locale_emulator_path: emulator.trim() || null,
        agy_path: agy.trim() || null,
        codex_path: codex.trim() || null,
        user_tools_dir: toolsDir.trim() || null,
      })
      setBindHost(result.bind_host)
      setPort(String(result.port))
      setWorkspace(result.workspace_root)
      setEmulator(result.locale_emulator_path ?? '')
      setAgy(result.agy_path ?? '')
      setCodex(result.codex_path ?? '')
      setToolsDir(result.user_tools_dir ?? '')
      // Flushed, so the page is no longer unsaved when onWorkspaceChange leaves it.
      flushSync(() => {
        markSaved([
          result.bind_host,
          String(result.port),
          result.workspace_root,
          result.locale_emulator_path ?? '',
          result.agy_path ?? '',
          result.codex_path ?? '',
          result.user_tools_dir ?? '',
        ])
        setSaved(true)
      })
      if (result.workspace_root !== host.workspace_root) onWorkspaceChange?.()
    } catch (err) {
      showError(detailMessage(err, 'Could not save the host settings.'))
    } finally {
      setBusy(false)
    }
  }

  // Saves on click, so it is not part of the form's baseline.
  const chooseLanActions = async (enabled: boolean) => {
    setLanActions(enabled)
    setBusy(true)
    try {
      setLanActions((await putLanHostActions(enabled)).lan_host_actions)
    } catch (err) {
      setLanActions(!enabled)
      showError(detailMessage(err, 'Could not change the switch.'))
    } finally {
      setBusy(false)
    }
  }

  const regenerate = async () => {
    setBusy(true)
    try {
      setToken((await regenerateToken()).token)
    } catch (err) {
      showError(detailMessage(err, 'Could not regenerate the token.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PartCard title="Host">
        <div className="flex flex-col gap-4">
          <div className="@container">
            <div className="grid max-w-xl grid-cols-1 @min-[560px]:grid-cols-2 gap-3">
              <Field label="Bind host">
                <input className={input} aria-describedby={restartNote} value={bindHost} onChange={(e) => setBindHost(e.target.value)} />
              </Field>
              <Field label="Port">
                <input className={input} aria-describedby={restartNote} inputMode="numeric" value={port} onChange={(e) => setPort(e.target.value)} />
              </Field>
              <p id={restartNote} className="-mt-3 text-meta text-muted @min-[560px]:col-span-2">Bind host and port take effect after restart.</p>
              <div className="@min-[560px]:col-span-2">
                <Field label="Workspace root">
                  <input className={input} value={workspace} onChange={(e) => setWorkspace(e.target.value)} />
                </Field>
              </div>
              <div className="@min-[560px]:col-span-2">
                <Field label="Locale Emulator">
                  <input className={input} value={emulator} onChange={(e) => setEmulator(e.target.value)} />
                </Field>
              </div>
              <div className="@min-[560px]:col-span-2">
                <Field label="agy path">
                  <input className={input} value={agy} onChange={(e) => setAgy(e.target.value)} />
                </Field>
                <p className="text-meta text-muted">Full path to agy.exe, or agy if it is on PATH. AGY runners and Let an agent extract use it.</p>
              </div>
              <div className="@min-[560px]:col-span-2">
                <Field label="Codex path">
                  <input className={input} value={codex} onChange={(e) => setCodex(e.target.value)} />
                </Field>
                <p className="text-meta text-muted">Full path to codex.exe, or codex if it is on PATH. Codex runners and the usage panel use it.</p>
              </div>
              <div className="@min-[560px]:col-span-2">
                <Field label="Extra tools folder">
                  <input className={input} value={toolsDir} onChange={(e) => setToolsDir(e.target.value)} />
                </Field>
              </div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <BusyButton className={primaryButton} disabled={busy} onClick={() => save()}>
              Save host settings
            </BusyButton>
            {saved && <span role="status" className="text-muted">Saved.</span>}
          </div>
          {saveError && <NoticeBox tone="error">{saveError}</NoticeBox>}
        </div>
      </PartCard>
      <PartCard title="LAN access">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="accent-indigo-solid"
            disabled={busy}
            checked={lanActions}
            onChange={(e) => void chooseLanActions(e.target.checked)}
          />
          Allow host actions from the LAN
        </label>
        <p className="mt-1 text-muted">
          Anyone with the access token can then create projects, set the game exe, install files into the game folder
          and start an agent that may download tools, from another device.
        </p>
      </PartCard>
      <PartCard title="Access token">
        <p className="text-muted">
          Regenerating the token ends every session, including this one. You will need the new link to get back in.
        </p>
        <BusyButton className={`${secondaryButton} mt-2`} disabled={busy} onClick={() => regenerate()}>
          Regenerate token
        </BusyButton>
        {token && (
          <div className="mt-3">
            <a href={tokenLink(token, host.port)} className="text-indigo underline">
              {tokenLink(token, host.port)}
            </a>
            <p className="mt-1">Every session has ended, including this one. Open the new link.</p>
          </div>
        )}
      </PartCard>
    </>
  )
}
