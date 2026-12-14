import { X } from 'lucide-react'
import { dismissToast, useToasts } from './toast'

/** The app's one stack of action-error toasts, top-right (full width under the top bar on a phone). */
export function Toaster() {
  const toasts = useToasts()
  if (toasts.length === 0) return null
  return (
    <section
      aria-label="Notifications"
      className="fixed top-4 right-4 z-[60] flex w-[360px] max-w-[calc(100vw-2rem)] flex-col gap-2 max-[720px]:top-14 max-[720px]:right-2 max-[720px]:left-2 max-[720px]:w-auto max-[720px]:max-w-none"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          role="alert"
          className="flex items-start gap-2 rounded-[10px] border border-crimson bg-surface px-3 py-2 text-body text-ink"
        >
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
      ))}
    </section>
  )
}
