import { useEffect } from 'react'
import { useBlocker } from 'react-router'
import { UnsavedPrompt } from '../settings/UnsavedPrompt'

/** While `when` holds, leaving the page (a link, Back, a reload, a closed tab) asks first. */
export function LeaveGuard({ when }: { when: boolean }) {
  const blocker = useBlocker(({ currentLocation, nextLocation }) => when && currentLocation.pathname !== nextLocation.pathname)
  useEffect(() => {
    if (!when) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [when])
  return blocker.state === 'blocked' ? <UnsavedPrompt onStay={blocker.reset} onDiscard={blocker.proceed} /> : null
}
