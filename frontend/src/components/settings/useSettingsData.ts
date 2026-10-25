import { useCallback, useEffect, useState } from 'react'
import { getProject, getSettings } from '../../services/api'
import type { ProjectOut, SettingsOut } from '../../types'

export interface SettingsData {
  project: ProjectOut
  settings: SettingsOut
}

export function useSettingsData(slug: string): {
  data: SettingsData | null
  failed: boolean
  refreshProject: () => void
} {
  const [data, setData] = useState<SettingsData | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    Promise.all([getProject(slug), getSettings()]).then(
      ([project, settings]) => {
        if (current) {
          setData({ project, settings })
          setFailed(false)
        }
      },
      () => {
        if (current) {
          setFailed(true)
        }
      },
    )
    return () => {
      current = false
    }
  }, [slug])

  const refreshProject = useCallback(() => {
    getProject(slug).then(
      (project) => {
        setData((prev) => (prev ? { ...prev, project } : null))
      },
      () => {},
    )
  }, [slug])

  return { data, failed, refreshProject }
}
