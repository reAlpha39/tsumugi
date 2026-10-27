"""Strip data for pipeline run stages."""

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Job

_PIPELINE_ORDER = ["draft", "review", "autofix", "rereview"]


def strip_stages(db: Session, job: Job) -> list[dict]:
    """Produces the list of stages for a pipeline job's strip and header."""
    summary = job.summary or {}
    options = job.options or {}

    # Query distinct (stage, line_id) in a single grouped query for the job
    lines_by_stage: dict[str, set[int]] = {}
    all_lines: set[int] = set()
    if job.id is not None:
        rows = (
            db.query(AiResponse.stage, AiResponse.line_id)
            .filter(AiResponse.job_id == job.id)
            .distinct()
            .all()
        )
        for stage, line_id in rows:
            lines_by_stage.setdefault(stage, set()).add(line_id)
            all_lines.add(line_id)

    # Inclusion rules
    include_draft = True
    draft_summary = summary.get("draft")
    if isinstance(draft_summary, dict) and draft_summary.get("selected") == 0:
        include_draft = False

    include_review = bool(options.get("review") or ("review" in summary))
    include_qc = True
    include_autofix = "autofix" in summary
    include_rereview = "rereview" in summary

    # Current stage resolution
    current_stage = summary.get("stage", "draft")
    curr_idx = _PIPELINE_ORDER.index(current_stage) if current_stage in _PIPELINE_ORDER else 0

    def get_state(stage_key: str) -> str:
        if job.finished_at is not None:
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
        draft_done = len(lines_by_stage.get("draft", set()))
        if isinstance(draft_summary, dict) and "selected" in draft_summary:
            draft_total = draft_summary["selected"]
        elif "files" in summary and isinstance(summary["files"], dict):
            draft_total = sum(summary["files"].values())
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
        review_done = len(lines_by_stage.get("review", set()))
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

    # 3. QC
    stages.append({
        "key": "qc",
        "label": "QC",
        "state": get_state("qc"),
        "done": len(all_lines),
        "total": None,
    })

    # 4. Auto-fix
    if include_autofix:
        autofix_done = len(lines_by_stage.get("autofix", set()))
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

    # 5. Re-review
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
            "done": None,
            "total": rereview_total,
        })

    return stages
