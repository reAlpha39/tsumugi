import { Suspense } from 'react'
import type { RouteObject } from 'react-router'
import App from './App'

// Above App, so it is on screen before the first page is: only then does React wait for that page instead of a placeholder.
export const appRoutes: RouteObject[] = [{ path: '*', element: <Suspense><App /></Suspense> }]
