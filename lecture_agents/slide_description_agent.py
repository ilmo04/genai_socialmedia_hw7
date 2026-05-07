"""Vision-based slide descriptions with cross-slide continuity."""

from __future__ import annotations

from pathlib import Path

from lecture_agents import config, json_schemas, json_utils, logging_utils, model_utils, paths as paths_mod


def _context_from_previous(slides: list[dict], max_slides: int = 4) -> str:
    if not slides:
        return "(No previous slides yet.)"
    tail = slides[-max_slides:]
    lines: list[str] = []
    for s in tail:
        n = s.get("slide_number")
        cd = s.get("concise_description", "")
        lines.append(f"Slide {n}: {cd}")
    return "\n".join(lines)


def run_slide_descriptions(project_dir: Path) -> Path:
    images = paths_mod.list_slide_image_paths(project_dir)
    if not images:
        raise FileNotFoundError(
            f"No slide PNGs in {paths_mod.slide_images_dir(project_dir)}. "
            "Run --step slide_descriptions after PDF rasterization populates this folder."
        )

    client = model_utils.get_client()
    system = (
        "You describe instructional slides for accessibility and narration planning. "
        "Output ONLY valid JSON matching the requested schema. "
        "Base every claim on the visible slide image. Do not invent text that is not legible; "
        "if unsure, mark visible_text conservatively. "
        "Show intellectual progression vs prior slides (continuity)."
    )

    slides_out: list[dict] = []
    rel_base = project_dir.resolve()

    for idx, img_path in enumerate(images):
        slide_number = idx + 1
        rel_image = img_path.resolve().relative_to(rel_base).as_posix()
        image_bytes = img_path.read_bytes()
        prev_ctx = _context_from_previous(slides_out)
        user = (
            f"You are analyzing slide {slide_number} of {len(images)}.\n"
            f"Previous slide summaries (context):\n{prev_ctx}\n\n"
            "Return a single JSON object matching the API schema (no extra keys).\n"
            "Fields:\n"
            '  "visible_text": transcribe readable text; use "" if none.\n'
            '  "visual_elements": strings (charts, photos, diagrams, bullets, layout).\n'
            '  "key_concepts": strings.\n'
            '  "pedagogical_role": why this slide exists in the lecture arc.\n'
            '  "continuity_from_previous": how it builds on or pivots from prior slides.\n'
            '  "concise_description": 2–4 sentences, non-trivial.\n'
            f"The image file for this slide is stored at relative path: {rel_image} (do not repeat in JSON).\n"
        )

        logging_utils.log_slide_progress("describing", slide_number, len(images))
        raw = model_utils.generate_json_from_vision(
            client,
            model=config.DEFAULT_GEMINI_MODEL,
            system_instruction=system,
            image_bytes=image_bytes,
            image_mime="image/png",
            user_text=user,
            response_json_schema=json_schemas.SLIDE_DESCRIPTION_ITEM_SCHEMA,
        )
        if not isinstance(raw, dict):
            raise TypeError(f"Slide {slide_number}: expected JSON object from model.")
        raw["slide_number"] = slide_number
        raw["image_path"] = rel_image
        required = (
            "visible_text",
            "visual_elements",
            "key_concepts",
            "pedagogical_role",
            "continuity_from_previous",
            "concise_description",
        )
        for k in required:
            if k not in raw:
                raise ValueError(f"Slide {slide_number}: missing key {k!r}")
        if not isinstance(raw["visual_elements"], list) or not isinstance(raw["key_concepts"], list):
            raise ValueError(f"Slide {slide_number}: visual_elements and key_concepts must be arrays.")
        slides_out.append(raw)

    doc = {"slides": slides_out}
    out_path = paths_mod.slide_description_json(project_dir)
    json_utils.write_json(out_path, doc, pretty=True)
    return out_path
