"""Shift-JIS is what a BGI script stores, and VNTextPatch corrupts what cp932 cannot hold without saying so.

Measured on the real tool: `–` (en dash), `é` and any emoji raise `UnicodeEncodeError`; `…` and `“ ”` encode fine, as
do plain ASCII and Japanese. VNTextPatch is worse than an error — it writes `?` for some of them, and an emoji produced
a script `extractlocal` could not read at all, both while exiting 0. So the build refuses here instead.
"""

from app.engines.base import ExportMessage

MAX_NAMED = 20  # enough to act on; a broken glossary can put hundreds of lines in one build


class UnencodableText(ValueError):
    """A build stopped because Shift-JIS cannot store exported text. `lines` names every offender, and the message
    names the first `MAX_NAMED`."""

    def __init__(self, lines: list[tuple[str, int]]):
        self.lines = lines
        shown = ", ".join(f"{rel}:{ordinal}" for rel, ordinal in lines[:MAX_NAMED])
        more = f" and {len(lines) - MAX_NAMED} more" if len(lines) > MAX_NAMED else ""
        plural = "line" if len(lines) == 1 else "lines"
        super().__init__(f"{len(lines)} {plural} hold text Shift-JIS cannot store: {shown}{more}")


def unencodable(messages: dict[str, list[ExportMessage]]) -> list[tuple[str, int]]:
    """Every `(relative_path, ordinal)` whose body or speaker cp932 cannot store, in export order.

    The speaker counts: `insertlocal` writes it into the entry's `name`, which is script text like any message.
    """
    return [
        (rel, m.ordinal)
        for rel, msgs in messages.items()
        for m in msgs
        if not all(_stores(t) for t in (m.body, m.speaker) if t is not None)
    ]


def _stores(text: str) -> bool:
    try:
        text.encode("cp932")
    except UnicodeEncodeError:
        return False
    return True
