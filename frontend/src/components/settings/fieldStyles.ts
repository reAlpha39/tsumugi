export const control = 'h-8 rounded-control border border-field bg-input px-2.5 text-body placeholder:text-muted disabled:cursor-not-allowed disabled:opacity-55'
/** The crimson border replaces the plain one: beside it, the plain one comes later in the built CSS and wins. */
export const invalidControl = control.replace('border-field', 'border-crimson')
export const input = `${control} w-full`
export const textarea = 'w-full rounded-control border border-field bg-input px-2.5 py-2 text-body placeholder:text-muted disabled:cursor-not-allowed disabled:opacity-55'
export const fieldLabel = 'text-meta text-muted'
