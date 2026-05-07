"""Instructional sequences: group slides into teaching units."""

from __future__ import annotations

import json
from pathlib import Path

from lecture_agents import json_schemas, json_utils, logging_utils, model_utils, validators
from lecture_agents.config import (
    ARC_JSON,
    DEFAULT_GEMINI_MODEL,
    PREMISE_JSON,
    SEQUENCE_JSON,
    SLIDE_DESCRIPTION_JSON,
)


def _dedupe_slide_assignments(seqs: list[dict], n: int) -> set[int]:
    """Keep first occurrence of each slide number across sequences; drop out-of-range values."""
    seen: set[int] = set()
    for s in seqs:
        sns = s.get("slide_numbers")
        if not isinstance(sns, list):
            s["slide_numbers"] = []
            continue
        kept: list[int] = []
        for num in sns:
            if not isinstance(num, int):
                raise ValueError("sequence.slide_numbers must contain only integers.")
            if num < 1 or num > n:
                continue
            if num in seen:
                continue
            kept.append(num)
            seen.add(num)
        s["slide_numbers"] = kept
    return seen


def _attach_missing_slides_to_first_sequence(seqs: list[dict], n: int, covered: set[int]) -> None:
    expected = set(range(1, n + 1))
    missing = sorted(expected - covered)
    if not missing:
        return
    if not seqs:
        raise ValueError("sequence.json: cannot repair missing slides without at least one sequence.")
    logging_utils.log_warning(
        f"Model omitted slides {missing}; prepending them to sequence {seqs[0].get('sequence_id', '(first)')}."
    )
    seqs[0]["slide_numbers"] = missing + list(seqs[0].get("slide_numbers") or [])


def run_sequence(project_dir: Path) -> Path:
    validators.validate_json_exists(project_dir / PREMISE_JSON, hint="Run --step premise first.")
    validators.validate_json_exists(project_dir / ARC_JSON, hint="Run --step arc first.")
    validators.validate_json_exists(project_dir / SLIDE_DESCRIPTION_JSON, hint="Run --step slide_descriptions first.")

    premise = json_utils.read_json(project_dir / PREMISE_JSON)
    arc = json_utils.read_json(project_dir / ARC_JSON)
    slides_doc = json_utils.read_json(project_dir / SLIDE_DESCRIPTION_JSON)
    slides = slides_doc.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError("slide_description.json: slides[] required.")
    n = len(slides)

    client = model_utils.get_client()
    system = (
        "You break a lecture into instructional sequences (smaller than acts if needed). "
        "Output ONLY valid JSON. Map every slide to exactly one sequence. "
        "Do not reference slides outside 1..N. "
        "You must include slide 1 through slide N with none missing and none duplicated."
    )
    all_slides = ", ".join(str(i) for i in range(1, n + 1))
    user = (
        f"There are {n} slides (numbers 1..{n}).\n"
        f"Mandatory: assign each of these integers exactly once across all slide_numbers arrays: {all_slides}.\n"
        "Return JSON: { \"sequences\": [ ... ] } where each item has:\n"
        '  "sequence_id": string e.g. "SEQ_1",\n'
        '  "title": string,\n'
        '  "slide_numbers": array of integers (1-based, each slide appears once total),\n'
        '  "instructional_goal": string,\n'
        '  "summary": string (what happens across these slides).\n\n'
        "Use premise.json, arc.json, and slide descriptions for coherence.\n\n"
        f"--- premise.json ---\n{json.dumps(premise, ensure_ascii=False)}\n\n"
        f"--- arc.json ---\n{json.dumps(arc, ensure_ascii=False)}\n\n"
        f"--- slide_description.json ---\n{json.dumps(slides_doc, ensure_ascii=False)}\n"
    )

    raw = model_utils.generate_json_from_text(
        client,
        model=DEFAULT_GEMINI_MODEL,
        system_instruction=system,
        user_text=user,
        response_json_schema=json_schemas.SEQUENCE_DOCUMENT_SCHEMA,
    )
    if not isinstance(raw, dict) or "sequences" not in raw:
        raise TypeError("sequence_agent: expected JSON object with sequences[].")
    seqs = raw["sequences"]
    if not isinstance(seqs, list) or not seqs:
        raise ValueError("sequence.json: sequences must be a non-empty array.")

    expected = set(range(1, n + 1))
    for s in seqs:
        for k in ("sequence_id", "title", "instructional_goal", "summary"):
            if k not in s or not isinstance(s[k], str):
                raise ValueError(f"sequence missing string field {k!r}")

    covered = _dedupe_slide_assignments(seqs, n)
    _attach_missing_slides_to_first_sequence(seqs, n, covered)
    covered = _dedupe_slide_assignments(seqs, n)

    if covered != expected:
        raise ValueError(
            f"sequence.json must partition slides 1..{n} exactly; got {sorted(covered)}."
        )

    out = project_dir / SEQUENCE_JSON
    json_utils.write_json(out, raw, pretty=True)
    return out
