import { useState, type ReactNode } from 'react'
import { putHostSettings, regenerateToken } from '../../services/api'
import type { HostSettings } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { detailMessage } from '../common/errors'
import { fieldLabel, input } from './fieldStyles'
import { useBaseline, useReportDirty } from './useDirty'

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
}: {
  host: HostSettings
  onDirtyChange?: (dirty: boolean) => void
}) {
  const [bindHost, setBindHost] = useState(host.bind_host)
  const [port, setPort] = useState(String(host.port))
  const [workspace, setWorkspace] = useState(host.workspace_root)
  const [emulator, setEmulator] = useState(host.locale_emulator_path ?? '')
  const [agy, setAgy] = useState(host.agy_path ?? '')
  const [toolsDir, setToolsDir] = useState(host.user_tools_dir ?? '')
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [tokenError, setTokenError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const { dirty, markSaved } = useBaseline([bindHost, port, workspace, emulator, agy, toolsDir])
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
        user_tools_dir: toolsDir.trim() || null,
      })
      setBindHost(result.bind_host)
      setPort(String(result.port))
      setWorkspace(result.workspace_root)
      setEmulator(result.locale_emulator_path ?? '')
      setAgy(result.agy_path ?? '')
      setToolsDir(result.user_tools_dir ?? '')
      markSaved([
        result.bind_host,
        String(result.port),
        result.workspace_root,
        result.locale_emulator_path ?? '',
        result.agy_path ?? '',
        result.user_tools_dir ?? '',
      ])
      setSaved(true)
    } catch (err) {
      setSaveError(detailMessage(err, 'Could not save the host settings.'))
    } finally {
      setBusy(false)
    }
  }

  const regenerate = async () => {
    setTokenError(null)
    setBusy(true)
    try {
      setToken((await regenerateToken()).token)
    } catch (err) {
      setTokenError(detailMessage(err, 'Could not regenerate the token.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="@container">
        <div className="grid max-w-xl grid-cols-1 @min-[560px]:grid-cols-2 gap-3">
          <Field label="Bind host">
            <input className={input} value={bindHost} onChange={(e) => setBindHost(e.target.value)} />
          </Field>
          <Field label="Port">
            <input className={input} inputMode="numeric" value={port} onChange={(e) => setPort(e.target.value)} />
          </Field>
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
          </div>
          <div className="@min-[560px]:col-span-2">
            <Field label="Extra tools folder">
              <input className={input} value={toolsDir} onChange={(e) => setToolsDir(e.target.value)} />
            </Field>
          </div>
        </div>
      </div>
      <div className="flex items-center gap-3">
        <button type="button" className={primaryButton} disabled={busy} onClick={() => void save()}>
          Save host settings
        </button>
        {saved ? (
          <span role="status" className="text-muted">
            Saved. Takes effect after restart.
          </span>
        ) : (
          <span className="text-muted">Takes effect after restart.</span>
        )}
      </div>
      {saveError && (
        <p role="alert" className="text-crimson">
          {saveError}
        </p>
      )}
      <div className="border-t border-rule pt-4">
        <h4 className="text-body font-semibold">Access token</h4>
        <p className="mt-1 text-muted">
          Regenerating the token ends every session, including this one. You will need the new link to get back in.
        </p>
        <button type="button" className={`${secondaryButton} mt-2`} disabled={busy} onClick={() => void regenerate()}>
          Regenerate token
        </button>
        {tokenError && (
          <p role="alert" className="mt-2 text-crimson">
            {tokenError}
          </p>
        )}
        {token && (
          <div className="mt-3">
            <a href={tokenLink(token, host.port)} className="text-indigo underline">
              {tokenLink(token, host.port)}
            </a>
            <p className="mt-1">Every session has ended, including this one. Open the new link.</p>
          </div>
        )}
      </div>
    </div>
  )
}
