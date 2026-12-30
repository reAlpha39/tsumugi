import { CircleAlert, CircleCheck, Info, TriangleAlert, X } from 'lucide-react'
import { useRef } from 'react'
import { dismissToast, holdToasts, releaseToasts, type Toast, useToasts } from './toast'

const TONES = {
  error: { role: 'alert', Icon: CircleAlert, border: 'border-crimson', icon: 'text-crimson' },
  warning: { role: 'status', Icon: TriangleAlert, border: 'border-ochre', icon: 'text-ochre-ink' },
  success: { role: 'status', Icon: CircleCheck, border: 'border-moss', icon: 'text-moss-ink' },
  info: { role: 'status', Icon: Info, border: 'border-rule', icon: 'text-muted' },
}

/**
 * The app's one stack of toasts, which answer the buttons: top-right, below the page's own header buttons and on the
 * page's right edge. Beside a button marked `data-toast-beside` (an open line's Close) it steps left to leave it free.
 * A toast is as wide as its text, so on a phone a short one leaves "Back to list" free.
 */
export function Toaster() {
  const toasts = useToasts()
  // Always there: a live region that arrives with its text already in it is often not announced.
  return <div aria-live="polite">{toasts.length > 0 && <Stack toasts={toasts} />}</div>
}

// Mounted only while toasts show, so a stack dismissed under the pointer starts the next one fresh.
function Stack({ toasts }: { toasts: readonly Toast[] }) {
  // Toasts stay while the pointer or keyboard focus is on the stack, and get their full time again after both leave.
  const over = useRef({ pointer: false, focus: false })
  const update = (next: { pointer: boolean; focus: boolean }) => {
    over.current = next
    if (next.pointer || next.focus) holdToasts()
    else releaseToasts()
  }
  return (
    <section
      aria-label="Notifications"
      onMouseEnter={() => update({ ...over.current, pointer: true })}
      onMouseLeave={() => update({ ...over.current, pointer: false })}
      onFocus={() => update({ ...over.current, focus: true })}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) update({ ...over.current, focus: false })
      }}
      className="fixed top-16 right-5 min-[721px]:[body:has([data-toast-beside])_&]:right-18 z-[60] flex max-w-[360px] flex-col items-end gap-2 max-[720px]:top-14 max-[720px]:right-2 max-[720px]:max-w-[calc(100vw-1rem)]"
    >
      {toasts.map((t) => {
        const { role, Icon, border, icon } = TONES[t.tone]
        return (
          <div key={t.id} role={role} className={`flex max-w-full items-start gap-2 rounded-[10px] border bg-surface px-3 py-2 text-body text-ink ${border}`}>
            <Icon size={16} aria-hidden="true" data-tone={t.tone} className={`mt-0.5 shrink-0 ${icon}`} />
            <p className="min-w-0 flex-1 [overflow-wrap:anywhere]">{t.message}</p>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismissToast(t.id)}
              className="shrink-0 rounded-[6px] p-0.5 text-muted hover:text-ink"
            >
              <X size={16} aria-hidden />
            </button>
          </div>
        )
      })}
    </section>
  )
}
