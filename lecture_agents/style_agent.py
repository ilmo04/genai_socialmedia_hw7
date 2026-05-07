"""Extract lecture delivery style from transcript → style.json (repo root)."""

from __future__ import annotations

from pathlib import Path

from lecture_agents import config, json_utils, model_utils, validators


def run_style_step(repo_root: Path) -> Path:
    transcript_path = repo_root / config.LECTURE_TRANSCRIPT_FILENAME
    validators.validate_file_exists(
        transcript_path,
        context="Run from repo root where lecture_transcript.txt lives.",
    )

    text = transcript_path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("lecture_transcript.txt is empty.")

    client = model_utils.get_client()
    system = (
        "You analyze classroom lecture transcripts. Output ONLY valid JSON. "
        "Every field must be grounded in the transcript: paraphrase observable patterns, "
        "do not invent anecdotes or claims that are not supported by the text. "
        "If something is unclear, say so in that field rather than guessing."
    )
    user = (
        "From the following lecture transcript, extract delivery and pedagogy style.\n\n"
        "Return JSON with exactly these keys:\n"
        '  "tone": string,\n'
        '  "pacing": string,\n'
        '  "explanation_style": string,\n'
        '  "engagement_style": string,\n'
        '  "humor_level": string,\n'
        '  "narration_style": string (how a voice-over should sound when teaching this material)\n'
        "Use evidence-based phrasing (e.g. 'often uses', 'tends to').\n\n"
        "--- TRANSCRIPT ---\n"
        f"{text}"
    )

    raw = model_utils.generate_json_from_text(
        client,
        model=config.DEFAULT_GEMINI_MODEL,
        system_instruction=system,
        user_text=user,
    )
    if not isinstance(raw, dict):
        raise TypeError("style_agent: expected JSON object from model.")
    required = (
        "tone",
        "pacing",
        "explanation_style",
        "engagement_style",
        "humor_level",
        "narration_style",
    )
    missing = [k for k in required if k not in raw or not isinstance(raw[k], str)]
    if missing:
        raise ValueError(f"style.json schema mismatch, missing or invalid keys: {missing}")

    out = repo_root / config.STYLE_JSON_FILENAME
    json_utils.write_json(out, raw, pretty=True)
    return out
