import type { JSX } from 'react'
import { Link } from 'react-router'
import { AppHeader } from '../components/layout/AppHeader'
import { usePageTitle } from '../components/layout/usePageTitle'
import { NewProjectFlow } from '../components/projects/NewProjectFlow'

export function NewProjectPage(): JSX.Element {
  usePageTitle('New project')
  return (
    <>
      <AppHeader />
      <main className="mx-auto flex max-w-[880px] flex-col gap-4 p-4 min-[720px]:p-6">
        <nav aria-label="Breadcrumb" className="text-meta text-muted">
          <Link to="/" className="text-indigo hover:underline">Projects</Link>
          {' / '}
          <span>New project</span>
        </nav>
        <h1 className="text-page font-semibold">New project</h1>
        <NewProjectFlow />
      </main>
    </>
  )
}
