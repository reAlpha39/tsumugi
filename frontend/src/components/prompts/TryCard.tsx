import { isDirty, parseLineIds, type StageState } from "./studioState";

export function TryCard({
  state,
  runners,
  runner,
  onRunner,
  onIds,
  onRandom,
  onRun,
  onStop,
  running,
  stopping,
  error,
  children,
}: {
  state: StageState;
  runners: string[];
  runner: string;
  onRunner: (value: string) => void;
  onIds: (value: string) => void;
  onRandom: () => void;
  onRun: () => void;
  onStop: () => void;
  running: boolean;
  stopping: boolean;
  error: string | null;
  children?: React.ReactNode;
}) {
  const parsed = parseLineIds(state.idsText);
  const button =
    "h-8 rounded-control border border-rule bg-surface px-3 text-body text-ink hover:bg-paper disabled:opacity-50";
  return (
    <section className="mt-4 rounded-card border border-rule p-4">
      <h2 className="text-heading font-semibold">Try it</h2>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label>
          Lines to try
          <input
            aria-label="Lines to try"
            className="block rounded-control border border-rule bg-surface p-2"
            value={state.idsText}
            onChange={(e) => onIds(e.target.value)}
          />
        </label>
        <button type="button" className={button} onClick={onRandom}>
          Random lines
        </button>
        <label>
          Runner
          <select
            aria-label="Runner"
            className="block rounded-control border border-rule bg-surface p-2"
            value={runner}
            onChange={(e) => onRunner(e.target.value)}
          >
            {runners.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        {running ? (
          <button
            type="button"
            className={button}
            disabled={stopping}
            onClick={onStop}
          >
            Stop
          </button>
        ) : (
          <button
            type="button"
            className={button}
            disabled={
              !runner ||
              !parsed.ids.length ||
              !!parsed.bad.length ||
              parsed.tooMany
            }
            onClick={onRun}
          >
            {isDirty(state) ? "Run both" : "Run"}
          </button>
        )}
      </div>
      {parsed.bad.length > 0 && (
        <p role="alert">Not a line id: {parsed.bad.join(", ")}</p>
      )}
      {parsed.tooMany && <p role="alert">At most 20 lines</p>}
      {error && <p role="alert">{error}</p>}
      {children}
    </section>
  );
}
