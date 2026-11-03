/** The scripts an import could not read, and that their lines are not imported. Renders nothing for an empty list. */
export function UnreadableNotice({ unreadable }: { unreadable: string[] }) {
  if (unreadable.length === 0) return null
  return (
    <div role="status" className="rounded-card border border-ochre/20 bg-ochre-tint px-4 py-3 text-meta text-ochre-ink">
      <p>
        {`${unreadable.length} ${unreadable.length === 1 ? 'script' : 'scripts'} could not be read. `}
        {unreadable.length === 1 ? 'Its lines are' : 'Their lines are'} not imported:
      </p>
      <ul className="mt-1 flex flex-col">
        {unreadable.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
    </div>
  )
}
