"""Derive lecture premise from slide descriptions."""

from __future__ import annotations

import json
from pathlib import Path

from lecture_agents import json_utils, model_utils, paths as paths_mod, validators
from lecture_agents.config import DEFAULT_GEMINI_MODEL, SLIDE_DESCRIPTION_JSON


def run_premise(project_dir: Path) -> Path:
    sd_path = project_dir / SLIDE_DESCRIPTION_JSON
    validators.validate_json_exists(
        sd_path,
        hint='Run --step slide_descriptions first.',
    )
    slide_doc = json_utils.read_json(sd_path)
    slides = slide_doc.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError(f"{SLIDE_DESCRIPTION_JSON} must contain a non-empty slides array.")

    client = model_utils.get_client()
    system = (
        "You design structured metadata for an academic lecture. Output ONLY valid JSON. "
        "Ground claims in the slide descriptions only; do not invent course policies or facts "
        "not supported by the slides."
    )
    user = (
        "From the following slide_description.json content, produce lecture premise metadata.\n\n"
        "Return JSON with exactly:\n"
        '  "lecture_thesis": string — the central claim or through-line of the lecture,\n'
        '  "learning_objective": string — what a student should be able to do or understand after,\n'
        '  "scope": string — what is in/out of scope for this deck,\n'
        '  "audience": string — implied student level and background.\n\n'
        "--- slide_description.json ---\n"
        + json.dumps(slide_doc, ensure_ascii=False)
    )

    raw = model_utils.generate_json_from_text(
        client,
        model=DEFAULT_GEMINI_MODEL,
        system_instruction=system,
        user_text=user,
    )
    if not isinstance(raw, dict):
        raise TypeError("premise_agent: expected JSON object from model.")
    for k in ("lecture_thesis", "learning_objective", "scope", "audience"):
        if k not in raw or not isinstance(raw[k], str) or not raw[k].strip():
            raise ValueError(f"premise.json missing or empty string field: {k}")

    out = paths_mod.premise_json(project_dir)
    json_utils.write_json(out, raw, pretty=True)
    return out
