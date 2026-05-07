"""Build act structure mapping slide numbers to narrative beats."""

from __future__ import annotations

import json
from pathlib import Path

from lecture_agents import json_utils, model_utils, validators
from lecture_agents.config import (
    ARC_JSON,
    DEFAULT_GEMINI_MODEL,
    PREMISE_JSON,
    SLIDE_DESCRIPTION_JSON,
)


def run_arc(project_dir: Path) -> Path:
    p_path = project_dir / PREMISE_JSON
    sd_path = project_dir / SLIDE_DESCRIPTION_JSON
    validators.validate_json_exists(p_path, hint="Run --step premise first.")
    validators.validate_json_exists(sd_path, hint="Run --step slide_descriptions first.")

    premise = json_utils.read_json(p_path)
    slides_doc = json_utils.read_json(sd_path)
    slides = slides_doc.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError("slide_description.json: slides[] required.")

    slide_numbers = [s.get("slide_number") for s in slides if isinstance(s.get("slide_number"), int)]
    if len(slide_numbers) != len(slides):
        raise ValueError("Every slide must have integer slide_number.")

    client = model_utils.get_client()
    system = (
        "You structure a lecture like a story arc for instructional design. Output ONLY valid JSON. "
        "Every act must reference real slide numbers from the input. "
        "Do not add slides that do not exist. "
        "Partitions should cover all slides exactly once."
    )
    user = (
        "Using premise.json and slide_description.json, partition the lecture into acts.\n\n"
        "Return JSON: { \"acts\": [ ... ] } where each act has exactly:\n"
        '  "act_id": string like "ACT_1",\n'
        '  "label": short name,\n'
        '  "slides": array of integers (slide indices, 1-based, contiguous groups),\n'
        '  "purpose": string,\n'
        '  "transition_out": string (how you hand off to the next act).\n\n'
        "Rules: every slide number from 1 to N appears in exactly one act; acts ordered; "
        "slides within an act sorted ascending.\n\n"
        f"--- premise.json ---\n{json.dumps(premise, ensure_ascii=False)}\n\n"
        f"--- slide_description.json ---\n{json.dumps(slides_doc, ensure_ascii=False)}\n"
    )

    raw = model_utils.generate_json_from_text(
        client,
        model=DEFAULT_GEMINI_MODEL,
        system_instruction=system,
        user_text=user,
    )
    if not isinstance(raw, dict) or "acts" not in raw:
        raise TypeError("arc_agent: expected JSON object with acts[].")
    acts = raw["acts"]
    if not isinstance(acts, list) or not acts:
        raise ValueError("arc.json: acts must be a non-empty array.")

    covered: set[int] = set()
    expected = set(range(1, len(slides) + 1))
    for a in acts:
        for k in ("act_id", "label", "purpose", "transition_out"):
            if k not in a or not isinstance(a[k], str):
                raise ValueError(f"arc act missing string field {k!r}")
        sns = a.get("slides")
        if not isinstance(sns, list):
            raise ValueError("act.slides must be an array of integers.")
        for n in sns:
            if not isinstance(n, int):
                raise ValueError("act.slides must contain only integers.")
            if n in covered:
                raise ValueError(f"Slide {n} appears in more than one act.")
            covered.add(n)
    if covered != expected:
        raise ValueError(
            f"arc.json slides must partition 1..{len(slides)} exactly; got {sorted(covered)} vs expected {sorted(expected)}."
        )

    out = project_dir / ARC_JSON
    json_utils.write_json(out, raw, pretty=True)
    return out
