import { useContext, type JSX } from 'react'
import { useNavigate } from 'react-router'
import { IsHostContext } from '../../context'
import type { HostSettings } from '../../types'
import { NoticeBox } from '../common/NoticeBox'
import { HostAccess } from './HostAccess'

export function HostAccessSection({ host, onDirtyChange }: {
  host: HostSettings
  onDirtyChange?: (dirty: boolean) => void
}): JSX.Element {
  const isHost = useContext(IsHostContext)
  const navigate = useNavigate()
  if (!isHost) {
    return <NoticeBox onPage>Host settings and the access token can be changed only on the machine that runs the server.</NoticeBox>
  }
  // To Projects, because the open project may not be in the new workspace.
  return <HostAccess host={host} onDirtyChange={onDirtyChange} onWorkspaceChange={() => void navigate('/')} />
}
