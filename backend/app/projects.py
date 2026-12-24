import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import Project, PromptTemplate
from app.db.session import open_db
from app.engines import detect
from app.engines.kirikiri.ks_parser import ParserConfig
from app.translation.prompt import DEFAULT_TEMPLATES

DB_NAME = "project.db"
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SUFFIX_ROOM = 8  # keeps "<slug>-<n>" within the 64-char slug limit
# Engines whose new projects do not start from the column defaults. CatSystem2 shows text at two sizes: the box is the
# small one, `cs2_normal_chars` the width of the normal one.
_STARTING_VALUES = {
    "catsystem2": {"chars_per_line": 80, "lines_per_box": 2, "parser_config": {"cs2_normal_chars": 68}},
}


@dataclass(frozen=True)
class ProjectContext:
    slug: str
    dir: Path
    Session: sessionmaker[Session]


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:64].strip("-")
    return slug or "project"


def check_inputs(game_path: Path, extracted_dir: Path | None, game_exe: str | None) -> None:
    if not game_path.is_dir():
        raise ValueError(f"game folder does not exist: {game_path}")
    if extracted_dir is not None and not extracted_dir.is_dir():
        raise ValueError(f"extracted folder does not exist: {extracted_dir}")
    if game_exe is not None:
        root = game_path.resolve()
        if not (root / game_exe).resolve().is_relative_to(root):
            raise ValueError(f"game exe must be inside the game folder: {game_exe}")


def create_project(
    settings: Settings,
    *,
    title: str,
    game_path: Path,
    extracted_dir: Path | None,
    game_exe: str | None,
    engine: str | None = None,
) -> ProjectContext:
    check_inputs(game_path, extracted_dir, game_exe)
    if engine is None:  # the route passes what it detected; a direct caller gets the same answer here
        engine = (detected := detect(settings, game_path)) and detected.engine_name() or "kirikiri"
    root = settings.workspace_root
    root.mkdir(parents=True, exist_ok=True)
    base = slugify(title)
    slug, n = base, 1
    while True:
        try:
            (root / slug).mkdir()
            break
        except FileExistsError:
            n += 1
            slug = f"{base[: 64 - _SUFFIX_ROOM]}-{n}"
    folder = root / slug
    session_factory = open_db(folder / DB_NAME)
    name, system_prompt, user_prompt = DEFAULT_TEMPLATES["draft"]
    with session_factory() as db:
        db.add(
            Project(
                id=slug,
                title=title,
                game_path=str(game_path),
                game_exe=game_exe,
                extracted_dir=str(extracted_dir) if extracted_dir else None,
                engine=engine,
                **_STARTING_VALUES.get(engine, {}),
            )
        )
        db.add(
            PromptTemplate(
                stage="draft",
                name=name,
                system_prompt=system_prompt,
                user_prompt_template=user_prompt,
                is_active=True,
            )
        )
        db.commit()
    return ProjectContext(slug=slug, dir=folder, Session=session_factory)


def open_project(settings: Settings, slug: str) -> ProjectContext:
    if not _SLUG_RE.fullmatch(slug):
        raise KeyError(slug)
    folder = settings.workspace_root / slug
    if not (folder / DB_NAME).is_file():
        raise KeyError(slug)
    return ProjectContext(slug=slug, dir=folder, Session=open_db(folder / DB_NAME))


def list_projects(settings: Settings) -> list[Project]:
    root = settings.workspace_root
    if not root.is_dir():
        return []
    projects: list[Project] = []
    for folder in sorted(root.iterdir()):
        if not _SLUG_RE.fullmatch(folder.name) or not (folder / DB_NAME).is_file():
            continue
        with open_db(folder / DB_NAME)() as db:
            if project := db.get(Project, folder.name):
                projects.append(project)
    return projects


def parser_config(project: Project) -> ParserConfig:
    return ParserConfig.from_dict(dict(project.parser_config))
