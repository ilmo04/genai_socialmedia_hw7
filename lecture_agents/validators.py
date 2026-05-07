"""Input validation — fail fast with actionable messages."""

from __future__ import annotations

import json
from pathlib import Path


def validate_file_exists(path: Path, *, context: str = "") -> None:
    if not path.is_file():
        suffix = f" ({context})" if context else ""
        raise FileNotFoundError(f"Missing required file{suffix}: {path}")


def validate_json_exists(path: Path, *, hint: str = "") -> None:
    validate_file_exists(path)
    try:
        text = path.read_text(encoding="utf-8")
        json.loads(text)
    except json.JSONDecodeError as e:
        msg = f"Invalid JSON at {path}: {e}"
        if hint:
            msg = f"{msg}. {hint}"
        raise ValueError(msg) from e


def validate_directory(path: Path, *, context: str = "") -> None:
    if not path.is_dir():
        suffix = f" ({context})" if context else ""
        raise NotADirectoryError(f"Missing required directory{suffix}: {path}")
