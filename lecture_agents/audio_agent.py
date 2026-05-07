"""Gemini TTS: one MP3 per slide from narration JSON."""

from __future__ import annotations

import shutil
from pathlib import Path

from lecture_agents import config, json_utils, logging_utils, model_utils, paths as paths_mod, validators


def _require_ffmpeg(ffmpeg: str) -> None:
    if not shutil.which(ffmpeg):
        raise RuntimeError(
            f"ffmpeg not found on PATH ({ffmpeg!r}). Install ffmpeg and ensure it is available for MP3 encoding."
        )


def run_audio(project_dir: Path, *, ffmpeg_binary: str = "ffmpeg") -> Path:
    _require_ffmpeg(ffmpeg_binary)

    nar_path = paths_mod.narration_json(project_dir)
    validators.validate_json_exists(
        nar_path,
        hint="Run --step narration first.",
    )
    doc = json_utils.read_json(nar_path)
    slides = doc.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError("slide_description_narration.json must contain non-empty slides[].")

    audio_out = paths_mod.audio_dir(project_dir)
    client = model_utils.get_client()

    for item in slides:
        sn = item.get("slide_number")
        if not isinstance(sn, int):
            raise ValueError("Each narration entry needs integer slide_number.")
        nar = item.get("narration") or {}
        text = nar.get("text") if isinstance(nar, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Slide {sn}: missing narration text.")

        mp3_name = f"slide_{sn:03d}.mp3"
        out_mp3 = audio_out / mp3_name

        # TTS: exact recitation; style hint only (per Gemini TTS guidance).
        tts_prompt = (
            "Read the following lecture narration aloud for students. "
            "Speak clearly in a calm instructor voice. "
            "Do not add filler, disclaimers, or extra sentences. "
            "Do not change wording. Read verbatim:\n\n"
            f"{text.strip()}"
        )

        logging_utils.log_slide_progress("audio", sn, len(slides))
        model_utils.write_tts_mp3_via_wav(
            client,
            tts_model=config.DEFAULT_TTS_MODEL,
            voice_name=config.DEFAULT_TTS_VOICE,
            tts_prompt=tts_prompt,
            out_mp3=out_mp3,
            ffmpeg_binary=ffmpeg_binary,
        )

        # Verify file written
        validators.validate_file_exists(out_mp3, context="TTS output")

    return audio_out
