import type { RouteObject } from 'react-router'
import App from './App'

export const appRoutes: RouteObject[] = [{ path: '*', element: <App /> }]
