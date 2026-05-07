"""Per-slide narration scripts grounded in slide image and lecture structure."""

from __future__ import annotations

import json
from pathlib import Path

from lecture_agents import config, json_utils, logging_utils, model_utils, paths as paths_mod, validators


def _prev_narration_context(items: list[dict], max_items: int = 3) -> str:
    if not items:
        return "(No previous narrations yet.)"
    tail = items[-max_items:]
    lines = []
    for it in tail:
        n = it.get("slide_number")
        txt = (it.get("narration") or {}).get("text", "")
        lines.append(f"Slide {n}: {txt[:400]}...")
    return "\n".join(lines)


def run_narration(repo_root: Path, project_dir: Path) -> Path:
    validators.validate_json_exists(paths_mod.style_json_path(repo_root), hint="Run --step style first.")
    validators.validate_json_exists(paths_mod.premise_json(project_dir), hint="Run --step premise first.")
    validators.validate_json_exists(paths_mod.arc_json(project_dir), hint="Run --step arc first.")
    validators.validate_json_exists(paths_mod.sequence_json(project_dir), hint="Run --step sequence first.")
    validators.validate_json_exists(paths_mod.slide_description_json(project_dir), hint="Run --step slide_descriptions first.")

    style = json_utils.read_json(paths_mod.style_json_path(repo_root))
    premise = json_utils.read_json(paths_mod.premise_json(project_dir))
    arc = json_utils.read_json(paths_mod.arc_json(project_dir))
    sequence = json_utils.read_json(paths_mod.sequence_json(project_dir))
    slide_doc = json_utils.read_json(paths_mod.slide_description_json(project_dir))
    slides_meta = slide_doc.get("slides")
    if not isinstance(slides_meta, list) or not slides_meta:
        raise ValueError("slide_description.json: slides[] required.")

    image_paths = paths_mod.list_slide_image_paths(project_dir)
    if len(image_paths) != len(slides_meta):
        raise ValueError(
            f"Slide image count ({len(image_paths)}) does not match slide_description count ({len(slides_meta)})."
        )

    client = model_utils.get_client()
    system = (
        "You write spoken lecture narration for an educational video. Output ONLY valid JSON. "
        "The narration must be faithful to what is visible on the slide image and the provided metadata. "
        "Do not invent statistics, quotes, or on-slide text that are not supported by the inputs. "
        "If the slide is sparse, explain the role of the slide in the arc without fabricating content. "
        f"Target spoken length: {config.NARRATION_SECONDS_MIN}–{config.NARRATION_SECONDS_MAX} seconds "
        "(roughly 28–55 words per 15s at moderate pace — stay within band). "
        "Set estimated_seconds to an integer in that inclusive range."
    )

    narrations: list[dict] = []

    for idx, meta in enumerate(slides_meta):
        slide_number = idx + 1
        if meta.get("slide_number") != slide_number:
            logging_utils.log_warning(
                f"slide_description slide_number mismatch at index {idx}; enforcing {slide_number}."
            )
        img_path = image_paths[idx]
        image_bytes = img_path.read_bytes()

        ctx = _prev_narration_context(narrations)
        user = (
            f"Slide {slide_number} of {len(slides_meta)}.\n"
            "style.json (delivery constraints):\n"
            f"{json.dumps(style, ensure_ascii=False)}\n\n"
            "premise.json:\n"
            f"{json.dumps(premise, ensure_ascii=False)}\n\n"
            "arc.json:\n"
            f"{json.dumps(arc, ensure_ascii=False)}\n\n"
            "sequence.json:\n"
            f"{json.dumps(sequence, ensure_ascii=False)}\n\n"
            "This slide's slide_description entry:\n"
            f"{json.dumps(meta, ensure_ascii=False)}\n\n"
            "Recent prior narration (do not repeat verbatim; maintain continuity):\n"
            f"{ctx}\n\n"
            "Return a single JSON object:\n"
            '  "slide_number": integer,\n'
            '  "narration": { "text": string, "estimated_seconds": integer }\n'
            f"estimated_seconds must be between {config.NARRATION_SECONDS_MIN} and {config.NARRATION_SECONDS_MAX} inclusive.\n"
        )

        logging_utils.log_slide_progress("narration", slide_number, len(slides_meta))
        raw = model_utils.generate_json_from_vision(
            client,
            model=config.DEFAULT_GEMINI_MODEL,
            system_instruction=system,
            image_bytes=image_bytes,
            image_mime="image/png",
            user_text=user,
        )
        if not isinstance(raw, dict):
            raise TypeError(f"Slide {slide_number}: expected JSON object from model.")
        raw["slide_number"] = slide_number
        nar = raw.get("narration")
        if not isinstance(nar, dict):
            raise ValueError(f"Slide {slide_number}: missing narration object.")
        text = nar.get("text")
        est = nar.get("estimated_seconds")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Slide {slide_number}: narration.text required.")
        if not isinstance(est, int):
            raise ValueError(f"Slide {slide_number}: narration.estimated_seconds must be integer.")
        if est < config.NARRATION_SECONDS_MIN or est > config.NARRATION_SECONDS_MAX:
            raise ValueError(
                f"Slide {slide_number}: estimated_seconds {est} outside "
                f"[{config.NARRATION_SECONDS_MIN}, {config.NARRATION_SECONDS_MAX}]."
            )
        narrations.append({"slide_number": slide_number, "narration": {"text": text.strip(), "estimated_seconds": est}})

    out_doc = {"slides": narrations}
    out_path = paths_mod.narration_json(project_dir)
    json_utils.write_json(out_path, out_doc, pretty=True)
    return out_path
