"""The Overview page's usage section: spend per runner, Scan, Speaker naming, Assistant and earlier runs."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.usage import assistant_usage
from app.db.models import Job
from app.translation.events import figures_with_stages, stage_figures

STAGE_ORDER = ["draft", "autofix", "review", "fluency", "route_review", "rereview_check", "escalate", "judge", "fallback"]
SPECIAL = {"prepare": ("scan", "Reference"), "names": ("naming", "Speaker naming")}
RUNNER_OF = {"route_review": "review", "rereview_check": "escalate"}  # a stage that runs on another one's runner
EARLIER = ("earlier", "Earlier runs (runner not recorded)")
TAIL = ["scan", "naming", "assistant", "earlier"]


def _stage_rank(stage: str) -> int:
    return STAGE_ORDER.index(stage) if stage in STAGE_ORDER else len(STAGE_ORDER)


@dataclass
class _Row:
    id: str
    label: str
    calls: int | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    costs: list[float] = field(default_factory=list)
    stages: set[str] = field(default_factory=set)
    kinds: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    calls_unknown: bool = False  # a part with tokens but no call count: a partial total would mislead
    unpriced: bool = False  # a part with tokens but no reported cost

    def add(self, calls: int | None, tokens_in: int | None, tokens_out: int | None, cost: float | None) -> None:
        has_tokens = bool(tokens_in or tokens_out)
        if calls is not None:
            self.calls = (self.calls or 0) + calls
        elif has_tokens:
            self.calls_unknown = True
        self.tokens_in += tokens_in or 0
        self.tokens_out += tokens_out or 0
        if cost is not None:
            self.costs.append(cost)
        elif has_tokens:
            self.unpriced = True

    def out(self) -> dict:
        kind = next(iter(self.kinds)) if len(self.kinds) == 1 else None
        cost = sum(self.costs) if self.costs else None
        label = None if cost is not None else ("subscription" if kind in ("agy", "codex") else "not_reported")
        return {
            "id": self.id, "label": self.label, "detail": ", ".join(sorted(self.names)) or None, "kind": kind,
            "stages": sorted(self.stages, key=_stage_rank), "calls": None if self.calls_unknown else self.calls,
            "tokens_in": self.tokens_in, "tokens_out": self.tokens_out, "cost": cost, "cost_label": label,
        }

    @property
    def empty(self) -> bool:
        return not self.calls and not self.tokens_in and not self.tokens_out and not self.costs

    @property
    def rank(self) -> tuple[int, int]:
        if self.id in TAIL:
            return 1, TAIL.index(self.id)
        return 0, min(_stage_rank(s) for s in self.stages)


def _job_figures(db: Session, job: Job) -> tuple[dict, dict | None]:
    """The job's stored figures (else counted from its events) and its per-stage split, None when trimmed away."""
    summary = job.summary or {}
    figures = summary.get("figures")
    if figures is None:
        figures = figures_with_stages(db, job.id)
    by_stage = figures.get("by_stage")
    if by_stage is None and not summary.get("trimmed"):
        by_stage = stage_figures(db, job.id)
    return figures, by_stage


def _row(rows: dict[str, _Row], row_id: str, label: str) -> _Row:
    return rows.setdefault(row_id, _Row(row_id, label))


def _runner_row(rows: dict[str, _Row], record: dict, stage: str) -> _Row:
    row = _row(rows, f"runner:{record['name']}:{record['kind']}", record["name"])
    row.stages.add(stage)
    row.kinds.add(record["kind"])
    return row


def _special_row(rows: dict[str, _Row], job: Job, key: str, records: dict) -> _Row:
    row = _row(rows, *SPECIAL[key])
    record = records.get(key) or {}
    if record:
        row.kinds.add(record["kind"])
    if name := record.get("name") or (job.runner or {}).get("name"):
        row.names.add(name)
    return row


def _add_job(db: Session, rows: dict[str, _Row], job: Job) -> None:
    summary, options = job.summary or {}, job.options or {}
    records = summary.get("runners") or {}
    figures, by_stage = _job_figures(db, job)
    if by_stage is None:  # trimmed before per-stage figures were kept: the stored totals, calls unknown
        key = "prepare" if options.get("prepare") else "names" if options.get("name_speakers") else None
        row = _special_row(rows, job, key, records) if key else _row(rows, *EARLIER)
        row.add(None, figures.get("tokens_in"), figures.get("tokens_out"), figures.get("cost"))
        return
    for stage, part in by_stage.items():
        if stage in SPECIAL:
            row = _special_row(rows, job, stage, records)
        elif record := records.get(RUNNER_OF.get(stage, stage)):
            row = _runner_row(rows, record, stage)
        else:
            row = _row(rows, *EARLIER)
        row.add(part["calls"], part["tokens_in"], part["tokens_out"], part["cost"])


def _assistant_row(db: Session) -> _Row | None:
    used = assistant_usage(db)
    if not used["calls"]:
        return None
    row = _Row("assistant", "Assistant", names=set(used["models"]))
    row.add(used["calls"], used["tokens_in"], used["tokens_out"], used["cost"])
    return row


def _run_seconds(jobs: list[Job]) -> float:
    return sum((j.finished_at - j.started_at).total_seconds() for j in jobs if j.started_at and j.finished_at)


def usage(db: Session) -> dict:
    # Neither extraction nor the standing Assistant job is a run; the Assistant's usage is assistant_usage().
    jobs = [j for j in db.scalars(select(Job).order_by(Job.id)) if not (j.options or {}).get("extract")]
    runs = [j for j in jobs if not (j.options or {}).get("assistant")]
    rows: dict[str, _Row] = {}
    for job in runs:
        _add_job(db, rows, job)
    if (assistant := _assistant_row(db)) is not None:
        rows["assistant"] = assistant
    kept = sorted((r for r in rows.values() if not r.empty), key=lambda r: r.rank)
    out = [r.out() for r in kept]
    costs = [r["cost"] for r in out if r["cost"] is not None]
    return {
        "totals": {
            "runs": sum(1 for j in runs if j.started_at),
            "run_seconds": float(_run_seconds(runs)),
            "tokens_in": sum(r["tokens_in"] for r in out), "tokens_out": sum(r["tokens_out"] for r in out),
            "cost": sum(costs) if costs else None,
            "cost_complete": not any(r.unpriced for r in kept),
        },
        "rows": out,
    }
