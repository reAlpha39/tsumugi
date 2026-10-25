import type { JSX } from 'react'
import { Navigate, useLocation, useParams } from 'react-router'
import { DEFAULT_SECTION } from '../../components/settings/sections'

export function SettingsIndex(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { hash } = useLocation()
  return <Navigate to={{ pathname: `/p/${slug}/settings/${DEFAULT_SECTION}`, hash }} replace />
}
