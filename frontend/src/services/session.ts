import { ApiError, request } from './api'

/** Shown wherever the server answers 401. */
export const OPEN_LINK_MESSAGE = 'Open the link printed by start.bat (it includes the access token).'

export type Session = { ok: true; isHost: boolean; hostActions: boolean } | { ok: false }

/** Trades a `?token=` link for the session cookie, removes the token from the address bar, then asks who we are. */
export async function bootstrapSession(): Promise<Session> {
  try {
    const params = new URLSearchParams(location.search)
    const token = params.get('token')
    if (token !== null) {
      try {
        await request<void>('POST', '/api/session', { token })
      } finally {
        params.delete('token')
        const rest = params.toString()
        history.replaceState(history.state, '', location.pathname + (rest ? `?${rest}` : '') + location.hash)
      }
    }
    const { is_host, host_actions } = await request<{ is_host: boolean; host_actions: boolean }>('GET', '/api/session')
    return { ok: true, isHost: is_host, hostActions: host_actions }
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return { ok: false }
    throw err
  }
}
