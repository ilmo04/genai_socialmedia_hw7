"""JSON Schema fragments for Gemini structured output (reduces malformed JSON)."""

from __future__ import annotations

# One slide description (slide_number / image_path are filled in by Python after the call)
SLIDE_DESCRIPTION_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "visible_text": {"type": "string", "description": "Legible on-slide text; empty if none."},
        "visual_elements": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Charts, diagrams, photos, bullets, layout cues.",
        },
        "key_concepts": {"type": "array", "items": {"type": "string"}},
        "pedagogical_role": {"type": "string"},
        "continuity_from_previous": {"type": "string"},
        "concise_description": {"type": "string"},
    },
    "required": [
        "visible_text",
        "visual_elements",
        "key_concepts",
        "pedagogical_role",
        "continuity_from_previous",
        "concise_description",
    ],
}

SEQUENCE_DOCUMENT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "sequences": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "sequence_id": {"type": "string"},
                    "title": {"type": "string"},
                    "slide_numbers": {"type": "array", "items": {"type": "integer"}},
                    "instructional_goal": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": [
                    "sequence_id",
                    "title",
                    "slide_numbers",
                    "instructional_goal",
                    "summary",
                ],
            },
        }
    },
    "required": ["sequences"],
}
