"""Human-friendly terminal progress and status logging for the lecture pipeline."""

from __future__ import annotations

import sys
from pathlib import Path


def _emit(line: str) -> None:
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        safe = line.encode(enc, errors="replace").decode(enc, errors="replace")
        print(safe, flush=True)


def _step_title(step_name: str) -> str:
    return step_name.replace("_", " ").title()


def log_pipeline_start() -> None:
    _emit("Starting lecture pipeline...")


def log_pipeline_end(*, success: bool) -> None:
    if success:
        _emit("Lecture pipeline finished successfully.")
    else:
        _emit("Lecture pipeline did not complete successfully.")


def log_step_start(
    step_name: str,
    *,
    step_index: int | None = None,
    total_steps: int | None = None,
    description: str | None = None,
) -> None:
    if description and step_index is not None and total_steps is not None:
        _emit(f"Step {step_index} of {total_steps}: {description}")
    elif description:
        _emit(description)
    else:
        _emit(f"Starting {_step_title(step_name)} step.")


def log_step_progress(message: str) -> None:
    _emit(message)


def log_step_success(step_name: str, *, elapsed_seconds: float | None = None) -> None:
    label = _step_title(step_name)
    if elapsed_seconds is not None:
        _emit(f"{label} step completed in {elapsed_seconds:.1f} seconds.")
    else:
        _emit(f"{label} step completed.")


def log_file_written(label: str, path: Path | str) -> None:
    _emit(f"{label} written successfully: {path}")


def log_warning(message: str) -> None:
    _emit(f"Warning: {message}")


def log_error(message: str) -> None:
    _emit(f"Error: {message}")


def log_slide_progress(action: str, slide_number: int, total_slides: int) -> None:
    """
    action: "describing" | "narration" | "audio"
    """
    templates = {
        "describing": "Describing slide {n} of {t}...",
        "narration": "Generating narration for slide {n} of {t}...",
        "audio": "Generating audio for slide {n} of {t}...",
    }
    tmpl = templates.get(action, "Processing slide {n} of {t}...")
    _emit(tmpl.format(n=slide_number, t=total_slides))


def log_phase_summary(step_name: str, summary_lines: list[str]) -> None:
    if not summary_lines:
        return
    _emit(f"{_step_title(step_name)} - summary:")
    for line in summary_lines:
        _emit(f"  · {line}")


def log_pipeline_step_failed(step_name: str) -> None:
    _emit(f"Pipeline failed during {step_name.replace('_', ' ')} step.")


def log_info(message: str) -> None:
    """Generic status line (use sparingly; prefer log_step_progress)."""
    _emit(message)
