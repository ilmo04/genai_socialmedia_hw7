#!/usr/bin/env python3
"""
Lecture pipeline runner: transcript + PDF → style, slide data, narration, audio, video.

Run from repo root:
  python run_lecture_pipeline.py --step all
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

from lecture_agents import json_utils, logging_utils, paths as paths_mod, validators
from lecture_agents.arc_agent import run_arc
from lecture_agents.audio_agent import run_audio
from lecture_agents.narration_agent import run_narration
from lecture_agents.premise_agent import run_premise
from lecture_agents.sequence_agent import run_sequence
from lecture_agents.slide_description_agent import run_slide_descriptions
from lecture_agents.slide_rasterizer import rasterize_pdf_to_project
from lecture_agents.style_agent import run_style_step
from lecture_agents.video_agent import run_video

STEP_DESCRIPTIONS: dict[str, str] = {
    "style": "Building style profile from lecture transcript...",
    "slide_descriptions": "Creating project folder, rasterizing slides, and generating slide descriptions...",
    "premise": "Deriving lecture premise from slide descriptions...",
    "arc": "Structuring lecture acts from premise and slides...",
    "sequence": "Mapping instructional sequences across slides...",
    "narration": "Generating per-slide narration scripts...",
    "audio": "Synthesizing narration audio (Gemini TTS)...",
    "video": "Assembling final video from slides and audio...",
}


def _fail(message: str, code: int = 1) -> None:
    logging_utils.log_error(message)
    sys.exit(code)


def _repo() -> Path:
    return paths_mod.resolve_repo_root(Path(__file__).resolve().parent)


def _require_project(repo: Path) -> Path:
    p = paths_mod.load_active_project_dir(repo)
    if p is None:
        _fail(
            "Missing active project folder. Run --step slide_descriptions first "
            "to create projects/project_<timestamp>/."
        )
    return p


def _invoke_step(
    step_name: str,
    fn: Callable[[], None],
    *,
    step_index: int | None,
    total_steps: int | None,
) -> None:
    desc = STEP_DESCRIPTIONS[step_name]
    logging_utils.log_step_start(
        step_name,
        step_index=step_index,
        total_steps=total_steps,
        description=desc,
    )
    t0 = time.monotonic()
    fn()
    logging_utils.log_step_success(step_name, elapsed_seconds=time.monotonic() - t0)


def cmd_style(repo: Path) -> None:
    validators.validate_file_exists(
        paths_mod.transcript_path(repo),
        context="Missing required file: lecture_transcript.txt",
    )
    logging_utils.log_step_progress("Reading lecture_transcript.txt and calling Gemini...")
    run_style_step(repo)
    out = paths_mod.style_json_path(repo)
    logging_utils.log_file_written("Style profile", out)
    logging_utils.log_phase_summary(
        "style",
        [
            f"Output: {out}",
            "Transcript-based delivery profile ready for narration.",
        ],
    )


def cmd_slide_descriptions(repo: Path, *, new_project: bool, pdf_override: Path | None) -> None:
    pdf = paths_mod.pdf_path(repo, override=pdf_override)
    validators.validate_file_exists(
        pdf,
        context=(
            "Missing required file: Lecture_17_AI_screenplays.pdf "
            "(place it next to run_lecture_pipeline.py or use --pdf / LECTURE_PDF_PATH)."
        ),
    )
    logging_utils.log_step_progress(f"Slide deck PDF: {pdf}")

    if new_project or paths_mod.load_active_project_dir(repo) is None:
        project = paths_mod.create_project_dir(repo)
        logging_utils.log_step_progress(
            f"Created project folder: {project.relative_to(repo)}",
        )
    else:
        project = paths_mod.load_active_project_dir(repo)
        assert project is not None
        logging_utils.log_step_progress(
            f"Using existing project folder: {project.relative_to(repo)}",
        )

    logging_utils.log_step_progress("Rasterizing slide deck into PNG images...")
    written = rasterize_pdf_to_project(pdf, project)
    logging_utils.log_step_progress(
        f"Generated {len(written)} slide images successfully.",
    )

    logging_utils.log_step_progress("Analyzing each slide with Gemini vision...")
    sd_path = run_slide_descriptions(project)
    logging_utils.log_file_written("Slide descriptions", sd_path)
    logging_utils.log_phase_summary(
        "slide_descriptions",
        [
            f"Project folder: {project}",
            f"Slides processed: {len(written)}",
            f"Images: {paths_mod.slide_images_dir(project)}",
            f"JSON: {sd_path}",
        ],
    )


def cmd_premise(repo: Path) -> None:
    project = _require_project(repo)
    validators.validate_json_exists(
        paths_mod.slide_description_json(project),
        hint="Please run --step slide_descriptions first.",
    )
    logging_utils.log_step_progress("Calling Gemini to build premise.json...")
    out = run_premise(project)
    logging_utils.log_file_written("Premise file", out)
    logging_utils.log_phase_summary(
        "premise",
        [
            f"Output: {out}",
            f"Project: {project}",
        ],
    )


def cmd_arc(repo: Path) -> None:
    project = _require_project(repo)
    validators.validate_json_exists(
        paths_mod.premise_json(project),
        hint="Please run --step premise first.",
    )
    validators.validate_json_exists(
        paths_mod.slide_description_json(project),
        hint="Please run --step slide_descriptions first.",
    )
    logging_utils.log_step_progress("Calling Gemini to build arc.json...")
    out = run_arc(project)
    arc_doc = json_utils.read_json(out)
    acts = arc_doc.get("acts", [])
    n_acts = len(acts) if isinstance(acts, list) else 0
    logging_utils.log_file_written("Arc file", out)
    logging_utils.log_phase_summary(
        "arc",
        [
            f"Output: {out}",
            f"Acts defined: {n_acts}",
        ],
    )


def cmd_sequence(repo: Path) -> None:
    project = _require_project(repo)
    validators.validate_json_exists(
        paths_mod.premise_json(project),
        hint="Please run --step premise first.",
    )
    validators.validate_json_exists(
        paths_mod.arc_json(project),
        hint="Please run --step arc first.",
    )
    validators.validate_json_exists(
        paths_mod.slide_description_json(project),
        hint="Please run --step slide_descriptions first.",
    )
    logging_utils.log_step_progress("Calling Gemini to build sequence.json...")
    out = run_sequence(project)
    seq_doc = json_utils.read_json(out)
    seqs = seq_doc.get("sequences", [])
    n_seq = len(seqs) if isinstance(seqs, list) else 0
    logging_utils.log_file_written("Sequence file", out)
    logging_utils.log_phase_summary(
        "sequence",
        [
            f"Output: {out}",
            f"Instructional sequences: {n_seq}",
        ],
    )


def cmd_narration(repo: Path) -> None:
    project = _require_project(repo)
    validators.validate_json_exists(
        paths_mod.style_json_path(repo),
        hint="Please run --step style first.",
    )
    validators.validate_json_exists(
        paths_mod.premise_json(project),
        hint="Please run --step premise first.",
    )
    validators.validate_json_exists(
        paths_mod.arc_json(project),
        hint="Please run --step arc first.",
    )
    validators.validate_json_exists(
        paths_mod.sequence_json(project),
        hint="Please run --step sequence first.",
    )
    validators.validate_json_exists(
        paths_mod.slide_description_json(project),
        hint="Please run --step slide_descriptions first.",
    )
    validators.validate_directory(
        paths_mod.slide_images_dir(project),
        context="Missing slide images folder. Please run --step slide_descriptions first.",
    )
    logging_utils.log_step_progress("Generating narration per slide (Gemini vision)...")
    out = run_narration(repo, project)
    nar_doc = json_utils.read_json(out)
    slides = nar_doc.get("slides", [])
    n_slides = len(slides) if isinstance(slides, list) else 0
    logging_utils.log_file_written("Narration file", out)
    logging_utils.log_phase_summary(
        "narration",
        [
            f"Output: {out}",
            f"Slides narrated: {n_slides}",
        ],
    )


def cmd_audio(repo: Path, *, ffmpeg_binary: str) -> None:
    project = _require_project(repo)
    validators.validate_json_exists(
        paths_mod.narration_json(project),
        hint="Please run --step narration first.",
    )
    logging_utils.log_step_progress("Synthesizing MP3 files with Gemini TTS (requires ffmpeg)...")
    audio_dir = run_audio(project, ffmpeg_binary=ffmpeg_binary)
    nar_doc = json_utils.read_json(paths_mod.narration_json(project))
    n = len(nar_doc.get("slides", []))
    logging_utils.log_step_progress(f"Wrote {n} MP3 file(s) under {audio_dir}")
    logging_utils.log_phase_summary(
        "audio",
        [
            f"Audio folder: {audio_dir}",
            f"MP3 count: {n}",
        ],
    )


def cmd_video(
    repo: Path,
    *,
    ffmpeg_binary: str,
    ffprobe_binary: str,
    animated_intro: bool,
) -> None:
    project = _require_project(repo)
    logging_utils.log_step_progress("Encoding video segments and concatenating (ffmpeg)...")
    final_path = run_video(
        project,
        ffmpeg_binary=ffmpeg_binary,
        ffprobe_binary=ffprobe_binary,
        animated_intro=animated_intro,
    )
    logging_utils.log_file_written("Final video", final_path)
    logging_utils.log_phase_summary(
        "video",
        [
            f"Output: {final_path}",
            f"Project folder: {project}",
        ],
    )


def cmd_all(
    repo: Path,
    *,
    new_project: bool,
    ffmpeg_binary: str,
    ffprobe_binary: str,
    pdf_override: Path | None,
    animated_intro: bool,
) -> None:
    steps: list[tuple[str, Callable[[], None]]] = [
        ("style", lambda: cmd_style(repo)),
        (
            "slide_descriptions",
            lambda: cmd_slide_descriptions(repo, new_project=new_project, pdf_override=pdf_override),
        ),
        ("premise", lambda: cmd_premise(repo)),
        ("arc", lambda: cmd_arc(repo)),
        ("sequence", lambda: cmd_sequence(repo)),
        ("narration", lambda: cmd_narration(repo)),
        ("audio", lambda: cmd_audio(repo, ffmpeg_binary=ffmpeg_binary)),
        (
            "video",
            lambda: cmd_video(
                repo,
                ffmpeg_binary=ffmpeg_binary,
                ffprobe_binary=ffprobe_binary,
                animated_intro=animated_intro,
            ),
        ),
    ]
    logging_utils.log_pipeline_start()
    total = len(steps)
    for i, (name, fn) in enumerate(steps, start=1):
        try:
            _invoke_step(name, fn, step_index=i, total_steps=total)
        except (FileNotFoundError, NotADirectoryError, RuntimeError, ValueError, TypeError, KeyError) as e:
            _friendly_failure(name, e)
            logging_utils.log_pipeline_end(success=False)
            sys.exit(1)
    logging_utils.log_pipeline_end(success=True)


def _friendly_failure(step: str, exc: BaseException) -> None:
    logging_utils.log_pipeline_step_failed(step)
    if isinstance(exc, FileNotFoundError):
        detail = getattr(exc, "filename", None) or str(exc)
        logging_utils.log_error(f"Missing required file: {detail}")
        blob = str(exc).replace("\\", "/")
        if "arc.json" in blob:
            logging_utils.log_error("Please run --step arc first.")
        elif "premise.json" in blob:
            logging_utils.log_error("Please run --step premise first.")
        elif "sequence.json" in blob:
            logging_utils.log_error("Please run --step sequence first.")
        elif "slide_description.json" in blob or "slide_descriptions" in blob.lower():
            logging_utils.log_error("Please run --step slide_descriptions first.")
        elif "slide_description_narration" in blob or "narration.json" in blob:
            logging_utils.log_error("Please run --step narration first.")
        elif "lecture_transcript" in blob:
            logging_utils.log_error("Place lecture_transcript.txt in the repo root next to the runner.")
        elif "Lecture_17" in blob and ".pdf" in blob:
            logging_utils.log_error(
                "Place Lecture_17_AI_screenplays.pdf in the repo root or pass --pdf / set LECTURE_PDF_PATH.",
            )
        return
    if isinstance(exc, NotADirectoryError):
        logging_utils.log_error(str(exc))
        return
    msg = str(exc)
    if step == "audio":
        m = re.search(r"Slide\s+(\d+)", msg, re.IGNORECASE)
        if m:
            logging_utils.log_error(f"Audio generation failed on slide {m.group(1)}.")
        else:
            logging_utils.log_error(f"Audio generation failed: {msg}")
        return
    if step == "narration":
        m = re.search(r"Slide\s+(\d+)", msg, re.IGNORECASE)
        if m:
            logging_utils.log_error(f"Narration generation failed on slide {m.group(1)}.")
        else:
            logging_utils.log_error(f"Narration step failed: {msg}")
        return
    if step == "video" and "Animated opening intro" in msg:
        logging_utils.log_error(msg)
        logging_utils.log_error(
            "Tip: re-run the video step with --no-animated-intro to skip Veo and use static slide 1."
        )
        return
    logging_utils.log_error(msg)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="Lecture AI pipeline (Gemini).")
    parser.add_argument(
        "--step",
        required=True,
        choices=[
            "style",
            "slide_descriptions",
            "premise",
            "arc",
            "sequence",
            "narration",
            "audio",
            "video",
            "all",
        ],
        help="Pipeline step to run.",
    )
    parser.add_argument(
        "--new-project",
        action="store_true",
        help="For slide_descriptions or all: create a new timestamped project folder instead of reusing the last one.",
    )
    parser.add_argument(
        "--ffmpeg",
        default="ffmpeg",
        help="ffmpeg executable name or path (default: ffmpeg).",
    )
    parser.add_argument(
        "--ffprobe",
        default="ffprobe",
        help="ffprobe executable name or path (default: ffprobe).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=None,
        help=(
            "Path to Lecture_17_AI_screenplays.pdf. "
            "Default: awesome-o/Lecture_17_AI_screenplays.pdf (repo root) or LECTURE_PDF_PATH env."
        ),
    )
    parser.add_argument(
        "--no-animated-intro",
        action="store_true",
        help=(
            "Disable Gemini Veo animated opening for slide 1; use the same static fit-to-frame "
            "encoding as other slides (no Veo call)."
        ),
    )
    args = parser.parse_args()
    animated_intro = not args.no_animated_intro

    repo = _repo()
    active_step = args.step

    try:
        if args.step == "all":
            cmd_all(
                repo,
                new_project=args.new_project,
                ffmpeg_binary=args.ffmpeg,
                ffprobe_binary=args.ffprobe,
                pdf_override=args.pdf,
                animated_intro=animated_intro,
            )
        elif args.step == "style":
            _invoke_step("style", lambda: cmd_style(repo), step_index=None, total_steps=None)
        elif args.step == "slide_descriptions":
            _invoke_step(
                "slide_descriptions",
                lambda: cmd_slide_descriptions(
                    repo,
                    new_project=args.new_project,
                    pdf_override=args.pdf,
                ),
                step_index=None,
                total_steps=None,
            )
        elif args.step == "premise":
            _invoke_step("premise", lambda: cmd_premise(repo), step_index=None, total_steps=None)
        elif args.step == "arc":
            _invoke_step("arc", lambda: cmd_arc(repo), step_index=None, total_steps=None)
        elif args.step == "sequence":
            _invoke_step("sequence", lambda: cmd_sequence(repo), step_index=None, total_steps=None)
        elif args.step == "narration":
            _invoke_step("narration", lambda: cmd_narration(repo), step_index=None, total_steps=None)
        elif args.step == "audio":
            _invoke_step(
                "audio",
                lambda: cmd_audio(repo, ffmpeg_binary=args.ffmpeg),
                step_index=None,
                total_steps=None,
            )
        elif args.step == "video":
            _invoke_step(
                "video",
                lambda: cmd_video(
                    repo,
                    ffmpeg_binary=args.ffmpeg,
                    ffprobe_binary=args.ffprobe,
                    animated_intro=animated_intro,
                ),
                step_index=None,
                total_steps=None,
            )
        else:
            parser.error(f"Unknown step: {args.step}")
    except (FileNotFoundError, NotADirectoryError, RuntimeError, ValueError, TypeError, KeyError) as e:
        _friendly_failure(active_step, e)
        sys.exit(1)

    if args.step != "all":
        logging_utils.log_step_progress("Done.")


if __name__ == "__main__":
    main()
