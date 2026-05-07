"""Repository root, project folder layout, and path resolution."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from lecture_agents import config


def resolve_repo_root(start: Path | None = None) -> Path:
    """Resolve repo root (directory containing run_lecture_pipeline.py)."""
    if start is None:
        start = Path(__file__).resolve().parent.parent
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / "run_lecture_pipeline.py").is_file():
            return candidate
    raise RuntimeError(
        "Could not locate repo root (expected run_lecture_pipeline.py next to lecture_agents/)."
    )


def state_file_path(repo_root: Path) -> Path:
    return repo_root / config.PIPELINE_STATE_FILENAME


def load_active_project_dir(repo_root: Path) -> Path | None:
    path = state_file_path(repo_root)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    rel = data.get("project_dir")
    if not rel or not isinstance(rel, str):
        return None
    project = (repo_root / rel).resolve()
    if not project.is_dir():
        return None
    return project


def save_active_project_dir(repo_root: Path, project_dir: Path) -> None:
    rel = project_dir.resolve().relative_to(repo_root.resolve())
    payload = {"project_dir": rel.as_posix()}
    state_file_path(repo_root).write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


def create_project_dir(repo_root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    project = repo_root / "projects" / f"project_{stamp}"
    project.mkdir(parents=True, exist_ok=True)
    save_active_project_dir(repo_root, project)
    return project


def transcript_path(repo_root: Path) -> Path:
    return repo_root / config.LECTURE_TRANSCRIPT_FILENAME


def pdf_path(repo_root: Path, *, override: Path | None = None) -> Path:
    """
    Path to Lecture_17_AI_screenplays.pdf.

    Resolution order:
    1. ``override`` (e.g. CLI ``--pdf``)
    2. Environment ``LECTURE_PDF_PATH`` if set
    3. ``repo_root / Lecture_17_AI_screenplays.pdf`` (awesome-o/Lecture_17_AI_screenplays.pdf)
    """
    if override is not None:
        return override.expanduser().resolve()
    env = os.environ.get(config.LECTURE_PDF_PATH_ENV, "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (repo_root / config.LECTURE_PDF_FILENAME).resolve()


def style_json_path(repo_root: Path) -> Path:
    return repo_root / config.STYLE_JSON_FILENAME


def slide_images_dir(project_dir: Path) -> Path:
    return project_dir / config.SLIDE_IMAGES_SUBDIR


def audio_dir(project_dir: Path) -> Path:
    d = project_dir / config.AUDIO_SUBDIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def slide_description_json(project_dir: Path) -> Path:
    return project_dir / config.SLIDE_DESCRIPTION_JSON


def premise_json(project_dir: Path) -> Path:
    return project_dir / config.PREMISE_JSON


def arc_json(project_dir: Path) -> Path:
    return project_dir / config.ARC_JSON


def sequence_json(project_dir: Path) -> Path:
    return project_dir / config.SEQUENCE_JSON


def narration_json(project_dir: Path) -> Path:
    return project_dir / config.NARRATION_JSON


def final_video_path(project_dir: Path) -> Path:
    return project_dir / config.FINAL_VIDEO_FILENAME


def list_slide_image_paths(project_dir: Path) -> list[Path]:
    folder = slide_images_dir(project_dir)
    if not folder.is_dir():
        return []
    paths = sorted(folder.glob("slide_*.png"))
    return paths
