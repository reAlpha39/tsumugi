"""Strip data for pipeline run stages."""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import AiResponse, Job

_PIPELINE_ORDER = ["draft", "review", "fluency", "autofix", "route_review", "rereview", "escalate"]
COMPLETED = ("done", "done_with_errors")  # a stopped or failed job also has finished_at, but did not complete


def _selected_nothing(summary: dict, key: str) -> bool:
    """True when the stage ran and found no line to work on."""
    entry = summary.get(key)
    return isinstance(entry, dict) and entry.get("selected") == 0


def strip_stages(db: Session, job: Job) -> list[dict]:
    """Produces the list of stages for a pipeline job's strip and header."""
    summary = job.summary or {}
    options = job.options or {}

    # Distinct lines per stage, and over the whole job, counted in the database (the SSE loop reads this twice a second)
    stage_counts: dict[str, int] = {}
    qc_done = 0
    if job.id is not None:
        job_rows = db.query(AiResponse).filter(AiResponse.job_id == job.id)
        stage_counts = dict(
            job_rows.with_entities(AiResponse.stage, func.count(func.distinct(AiResponse.line_id)))
            .group_by(AiResponse.stage)
            .all()
        )
        qc_done = job_rows.with_entities(func.count(func.distinct(AiResponse.line_id))).scalar() or 0
        # Route review and Re-review save their answers as `review` too, and Route review's closing messages save
        # `escalate`. The stages run one after another, so each one's own come between its start and the next one's.
        starts = summary.get("stage_starts") or {}
        route_start, rereview_start = starts.get("route_review"), starts.get("rereview")

        def answered(stage: str, after: int, until: int | None = None) -> int:
            rows = job_rows.filter(AiResponse.stage == stage, AiResponse.id > after)
            if until is not None:
                rows = rows.filter(AiResponse.id <= until)
            return rows.with_entities(func.count(func.distinct(AiResponse.line_id))).scalar() or 0

        if route_start is not None or rereview_start is not None:
            stage_counts["review"] = answered("review", 0, rereview_start if route_start is None else route_start)
        if route_start is not None:
            stage_counts["route_review"] = answered("review", route_start, rereview_start)
            if "escalate" in starts:
                stage_counts["escalate"] = answered("escalate", starts["escalate"])
        if rereview_start is not None:
            stage_counts["rereview"] = answered("review", rereview_start)

    # Inclusion rules
    draft_summary = summary.get("draft")
    if "draft" in summary:
        include_draft = not _selected_nothing(summary, "draft")
    else:  # an older job: Draft shows if it drafted, or no later stage ran (draft-only, or failed early)
        include_draft = stage_counts.get("draft", 0) > 0 or not any(key in summary for key in _PIPELINE_ORDER[1:])

    # A run with routes says at its start which of Review and Route review has lines (`route_select.stages_with_lines`).
    # Without this the one with none stood in the list as waiting, and left it when its turn came.
    lines_for = options.get("lines_for", ("review", "route_review"))
    will_review = options.get("review") and "review" in lines_for
    include_review = bool(will_review or "review" in summary) and not _selected_nothing(summary, "review")
    include_fluency = bool(options.get("fluency") or ("fluency" in summary)) and not _selected_nothing(
        summary, "fluency"
    )
    include_autofix = "autofix" in summary and not _selected_nothing(summary, "autofix")
    # Known when the run starts, like Review and Fluency: it runs on the Review runner over the routes the run saved
    will_route_review = (
        options.get("review") and options.get("route_review") and options.get("routes") and "route_review" in lines_for
    )
    include_route_review = bool(will_route_review or "route_review" in summary) and not _selected_nothing(
        summary, "route_review"
    )
    include_rereview = "rereview" in summary and not _selected_nothing(summary, "rereview")
    # Like auto-fix and re-review, and unlike review and fluency: a run with an escalate runner and nothing to escalate shows no item
    include_escalate = "escalate" in summary and not _selected_nothing(summary, "escalate")

    # Current stage resolution
    current_stage = summary.get("stage", "draft")
    curr_idx = _PIPELINE_ORDER.index(current_stage) if current_stage in _PIPELINE_ORDER else 0
    if not include_draft and curr_idx == 0:  # no Draft to highlight: the first stage that follows it is current
        # in _PIPELINE_ORDER[1:] order
        later_included = (
            include_review, include_fluency, include_autofix, include_route_review, include_rereview, include_escalate
        )
        curr_idx = next((i for i, included in enumerate(later_included, start=1) if included), 0)

    def get_state(stage_key: str) -> str:
        if job.status in COMPLETED:
            return "done"
        if stage_key == "qc":
            return "waiting"
        idx = _PIPELINE_ORDER.index(stage_key) if stage_key in _PIPELINE_ORDER else 0
        if idx < curr_idx:
            return "done"
        if idx == curr_idx:
            return "current"
        return "waiting"

    stages: list[dict] = []

    # 1. Draft
    if include_draft:
        draft_done = stage_counts.get("draft", 0)
        if isinstance(draft_summary, dict) and "selected" in draft_summary:
            draft_total = draft_summary["selected"]
        elif "files" in summary and isinstance(summary["files"], dict):
            draft_total = sum(n for n in summary["files"].values() if isinstance(n, int))
        else:
            draft_total = 0
        stages.append({
            "key": "draft",
            "label": "Draft",
            "state": get_state("draft"),
            "done": draft_done,
            "total": draft_total,
        })

    # 2. Review
    if include_review:
        review_done = stage_counts.get("review", 0)
        review_summary = summary.get("review")
        review_total = (
            review_summary.get("selected")
            if isinstance(review_summary, dict) and "selected" in review_summary
            else None
        )
        stages.append({
            "key": "review",
            "label": "Review",
            "state": get_state("review"),
            "done": review_done,
            "total": review_total,
        })

    # 3. Fluency
    if include_fluency:
        fluency_done = stage_counts.get("fluency", 0)
        fluency_summary = summary.get("fluency")
        fluency_total = (
            fluency_summary.get("selected")
            if isinstance(fluency_summary, dict) and "selected" in fluency_summary
            else None
        )
        stages.append({
            "key": "fluency",
            "label": "Fluency",
            "state": get_state("fluency"),
            "done": fluency_done,
            "total": fluency_total,
        })

    # 4. QC
    stages.append({
        "key": "qc",
        "label": "QC",
        "state": get_state("qc"),
        "done": qc_done,
        "total": None,
    })

    # 5. Auto-fix
    if include_autofix:
        autofix_done = stage_counts.get("autofix", 0)
        autofix_summary = summary.get("autofix")
        autofix_total = (
            autofix_summary.get("selected")
            if isinstance(autofix_summary, dict) and "selected" in autofix_summary
            else None
        )
        stages.append({
            "key": "autofix",
            "label": "Auto-fix",
            "state": get_state("autofix"),
            "done": autofix_done,
            "total": autofix_total,
        })

    # 6. Route review
    if include_route_review:
        read, state = stage_counts.get("route_review", 0), get_state("route_review")
        stages.append({
            "key": "route_review",
            "label": "Read-through",
            # no tick for a stage that read nothing, as when every route had too few lines for a session
            "state": "skipped" if state == "done" and not read else state,
            "done": read,
            "total": (summary.get("route_review") or {}).get("selected"),
        })

    # 7. Re-review
    if include_rereview:
        rereview_summary = summary.get("rereview")
        rereview_total = (
            rereview_summary.get("selected")
            if isinstance(rereview_summary, dict) and "selected" in rereview_summary
            else None
        )
        stages.append({
            "key": "rereview",
            "label": "Re-review",
            "state": get_state("rereview"),
            "done": stage_counts.get("rereview"),  # None: a run from before `stage_starts` cannot count it
            "total": rereview_total,
        })

    # 8. Escalate
    if include_escalate:
        escalate_done = stage_counts.get("escalate", 0)
        escalate_summary = summary.get("escalate")
        # A halted run leaves only {"selected": N} here, so nothing but `selected` is read
        escalate_total = (
            escalate_summary.get("selected")
            if isinstance(escalate_summary, dict) and "selected" in escalate_summary
            else None
        )
        stages.append({
            "key": "escalate",
            "label": "Escalate",
            "state": get_state("escalate"),
            "done": escalate_done,
            "total": escalate_total,
        })

    return stages
