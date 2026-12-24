import { useContext, useEffect, useRef, useState, type JSX } from 'react'
import { useLocation, useParams } from 'react-router'
import { NoticeBox } from '../../components/common/NoticeBox'
import { LAN_HINT } from '../../components/common/hostActions'
import { GetScriptsPanel } from '../../components/projects/GetScriptsPanel'
import { ImportPanel } from '../../components/projects/ImportPanel'
import { ENGINE_LABELS } from '../../components/projects/projectList'
import { control, fieldLabel, input } from '../../components/settings/fieldStyles'
import { PartCard } from '../../components/settings/PartCard'
import { SaveRow, useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useBaseline, useReportDirty } from '../../components/settings/useDirty'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { EngineContext, HostActionsContext, extractsByJob, importsDirectly, useShellRefresh } from '../../context'
import { updateGame, updateProject } from '../../services/api'
import type { InstallMethod, ProjectOut } from '../../types'

function Path({
  id,
  label,
  help,
  value,
  onChange,
}: {
  id: string
  label: string
  help?: string
  value: string
  onChange: (value: string) => void
}) {
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (ref.current) ref.current.scrollLeft = ref.current.scrollWidth
  }, [])

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className={fieldLabel}>
        {label}
      </label>
      <input ref={ref} id={id} className={input} value={value} onChange={(e) => onChange(e.target.value)} onBlur={(e) => { e.currentTarget.scrollLeft = e.currentTarget.scrollWidth }} />
      {help && <p className="text-meta text-muted">{help}</p>}
    </div>
  )
}

/** Where the game and its raw scripts are. These are paths the server reads and runs, so they follow the host-actions switch. */
export function GameSection({
  project,
  onDirtyChange,
}: {
  project: ProjectOut
  onDirtyChange?: (dirty: boolean) => void
}) {
  const hostActions = useContext(HostActionsContext)
  const state = useProjectSave()
  const [gamePath, setGamePath] = useState(project.game_path)
  const [extracted, setExtracted] = useState(project.extracted_dir ?? '')
  const [exe, setExe] = useState(project.game_exe ?? '')
  const [current, setCurrent] = useState(project) // as last saved
  const [moved, setMoved] = useState(false)

  const { dirty, markSaved } = useBaseline({ gamePath, extracted, exe })
  useReportDirty(dirty, onDirtyChange)

  const onSave = async () => {
    const body = { game_path: gamePath.trim(), extracted_dir: extracted.trim() || null, game_exe: exe.trim() || null }
    const saved = await state.save(() => updateGame(project.id, body))
    if (!saved) return
    markSaved({ gamePath, extracted, exe })
    setMoved(saved.game_path !== current.game_path || saved.extracted_dir !== current.extracted_dir)
    setCurrent(saved)
  }

  return (
    <PartCard id="game" title="Game">
      {hostActions ? (
        <>
          <div className="flex max-w-xl flex-col gap-3">
            <Path id="game-path" label="Game folder" value={gamePath} onChange={setGamePath} />
            <Path
              id="extracted-dir"
              label="Raw scripts folder"
              help={
                importsDirectly(project.engine)
                  ? `Not used for ${ENGINE_LABELS[project.engine]}: scripts are read directly from the game folder.`
                  : extractsByJob(project.engine)
                    ? 'Set by Extract with bundled tools below.'
                    : undefined
              }
              value={extracted}
              onChange={setExtracted}
            />
            <Path id="game-exe" label="Game exe" value={exe} onChange={setExe} />
          </div>
          <SaveRow
            label="Save game"
            state={state}
            onSave={() => void onSave()}
            note={moved ? 'Import again below to read the raw scripts from the new folder.' : null}
          />
        </>
      ) : (
        <NoticeBox>The game folders can be changed only on the machine that runs the server. {LAN_HINT}</NoticeBox>
      )}
    </PartCard>
  )
}

/** Which loader the built patch is installed through. Only a Kirikiri game that needs the unencrypted-script DLL has
 * a choice; a server refusal (a patch is installed) shows in the save row. */
export function LoaderSection({
  project,
  onDirtyChange,
}: {
  project: ProjectOut
  onDirtyChange?: (dirty: boolean) => void
}): JSX.Element | null {
  const state = useProjectSave()
  const [method, setMethod] = useState<InstallMethod>(project.install_method)
  const { dirty, markSaved } = useBaseline({ method })
  useReportDirty(dirty, onDirtyChange)

  if (project.engine !== 'kirikiri' || !(project.needs_unencrypted_dll || project.install_method === 'krkrpatch')) return null

  const onSave = async () => {
    const saved = await state.save(() => updateProject(project.id, { install_method: method }))
    if (saved) markSaved({ method })
  }

  return (
    <PartCard id="loader" title="Patch loader">
      <div className="flex max-w-xl flex-col gap-1">
        <label htmlFor="install-method" className={fieldLabel}>
          Loader for the patch
        </label>
        <select id="install-method" className={control} value={method} onChange={(e) => setMethod(e.target.value as InstallMethod)}>
          <option value="version_dll">version.dll (built-in)</option>
          <option value="krkrpatch">KrkrPatch loader (for games that reject version.dll)</option>
        </select>
      </div>
      <SaveRow label="Save loader" state={state} onSave={() => void onSave()} />
    </PartCard>
  )
}

/** The script import again, after the game folders or the parser settings changed. Kirikiri only: a BGI or Yu-ris
 * game's scripts come only from the extraction job, which imports them itself, and no parser setting applies. */
export function ReimportSection({ slug, onImported }: { slug: string; onImported: () => void }) {
  if (extractsByJob(useContext(EngineContext))) return null
  return (
    <PartCard id="reimport" title="Re-import">
      <p className="mb-3 text-muted">Reads the game&apos;s raw scripts again with the folders and parser settings above.</p>
      <ImportPanel slug={slug} onImported={onImported} />
    </PartCard>
  )
}

/** Gets the raw scripts, then imports them. A Kirikiri project follows the host-actions switch (playing the dump stays
 * on the host); a BGI, Yu-ris or Artemis project extracts with the bundled tools, which needs no host. */
export function GetScriptsSection({ slug, onImported }: { slug: string; onImported: () => void }) {
  const hostActions = useContext(HostActionsContext)
  const engine = useContext(EngineContext)
  if (engine !== 'kirikiri' && !extractsByJob(engine)) return null
  const byJob = extractsByJob(engine)
  return (
    <PartCard id="get-scripts" title="Get the raw scripts">
      {byJob || hostActions ? (
        <>
          <GetScriptsPanel slug={slug} onImported={onImported} />
        </>
      ) : (
        <NoticeBox>Getting the raw scripts works only on the machine that runs the server. {LAN_HINT}</NoticeBox>
      )}
    </PartCard>
  )
}

export function GamePage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { hash } = useLocation()
  const { data, failed, refreshProject } = useSettingsData(slug)
  const refreshShell = useShellRefresh()
  const { setDirty: reportToSettings } = useSettings()
  const [gameDirty, setGameDirty] = useState(false)
  const [loaderDirty, setLoaderDirty] = useState(false)
  useReportDirty(gameDirty || loaderDirty, reportToSettings)

  const onImported = () => {
    refreshShell()
    refreshProject()
  }

  const ready = Boolean(data)
  useEffect(() => {
    if (ready && hash) {
      document.getElementById(hash.slice(1))?.scrollIntoView()
    }
  }, [ready, hash])

  return (
    <SectionPage
      title="Game and raw scripts"
      failed={failed}
    >
      {data && (
        <>
          <GameSection
            key={data.project.extracted_dir ?? ''}
            project={data.project}
            onDirtyChange={setGameDirty}
          />
          <LoaderSection project={data.project} onDirtyChange={setLoaderDirty} />
          <ReimportSection slug={slug} onImported={onImported} />
          <GetScriptsSection slug={slug} onImported={onImported} />
        </>
      )}
    </SectionPage>
  )
}

