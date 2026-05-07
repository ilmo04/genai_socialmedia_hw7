"""Gemini client wrapper — text/vision JSON and TTS. No retries."""

from __future__ import annotations

import base64
import os
import re
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from lecture_agents import config


def _resolve_api_key() -> str:
    load_dotenv()
    for name in config.GEMINI_KEY_ENV:
        v = os.environ.get(name, "").strip()
        if v:
            return v
    raise RuntimeError(
        "No Gemini API key found. Set GEMINI_API_KEY or GOOGLE_API_KEY in .env or the environment."
    )


def get_client() -> genai.Client:
    return genai.Client(api_key=_resolve_api_key())


def _strip_json_fences(text: str) -> str:
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", t, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return t


def parse_json_text(text: str) -> dict | list:
    cleaned = _strip_json_fences(text)
    import json

    return json.loads(cleaned)


def _coerce_parsed_response(response: object, *, context: str) -> dict | list:
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        if isinstance(parsed, dict):
            return parsed
        dump = getattr(parsed, "model_dump", None)
        if callable(dump):
            return dump()
    text = getattr(response, "text", None)
    if not text:
        raise RuntimeError(f"Gemini returned empty output for {context}.")
    return parse_json_text(text)


def generate_json_from_text(
    client: genai.Client,
    *,
    model: str,
    system_instruction: str,
    user_text: str,
    response_json_schema: dict | None = None,
) -> dict | list:
    kwargs: dict = {
        "system_instruction": system_instruction,
        "temperature": 0.2,
        "response_mime_type": "application/json",
    }
    if response_json_schema is not None:
        kwargs["response_json_schema"] = response_json_schema
    config_gc = types.GenerateContentConfig(**kwargs)
    response = client.models.generate_content(
        model=model,
        contents=user_text,
        config=config_gc,
    )
    if not response.candidates:
        raise RuntimeError("Gemini returned no candidates for JSON text generation.")
    return _coerce_parsed_response(response, context="JSON text generation")


def generate_json_from_vision(
    client: genai.Client,
    *,
    model: str,
    system_instruction: str,
    image_bytes: bytes,
    image_mime: str,
    user_text: str,
    response_json_schema: dict | None = None,
) -> dict | list:
    kwargs: dict = {
        "system_instruction": system_instruction,
        "temperature": 0.2,
        "response_mime_type": "application/json",
    }
    if response_json_schema is not None:
        kwargs["response_json_schema"] = response_json_schema
    config_gc = types.GenerateContentConfig(**kwargs)
    parts = [
        types.Part.from_bytes(data=image_bytes, mime_type=image_mime),
        types.Part.from_text(text=user_text),
    ]
    contents = [types.Content(role="user", parts=parts)]
    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=config_gc,
    )
    if not response.candidates:
        raise RuntimeError("Gemini returned no candidates for vision JSON generation.")
    return _coerce_parsed_response(response, context="vision JSON generation")


def _pcm_to_wav_bytes(pcm: bytes, *, channels: int = 1, rate: int = 24000, sample_width: int = 2) -> bytes:
    import io

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def synthesize_speech_to_wav_bytes(
    client: genai.Client,
    *,
    model: str,
    voice_name: str,
    prompt_text: str,
) -> bytes:
    config_gc = types.GenerateContentConfig(
        response_modalities=["audio"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=voice_name,
                )
            )
        ),
    )
    response = client.models.generate_content(
        model=model,
        contents=prompt_text,
        config=config_gc,
    )
    if not response.candidates:
        raise RuntimeError("Gemini TTS returned no candidates.")
    parts = response.candidates[0].content.parts
    if not parts:
        raise RuntimeError("Gemini TTS returned no content parts.")
    inline = parts[0].inline_data
    if inline is None or inline.data is None:
        raise RuntimeError("Gemini TTS returned no inline audio data.")
    data = inline.data
    if isinstance(data, str):
        data = base64.b64decode(data)
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError(f"Unexpected TTS audio payload type: {type(data)}")
    return bytes(data)


def write_tts_mp3_via_wav(
    client: genai.Client,
    *,
    tts_model: str,
    voice_name: str,
    tts_prompt: str,
    out_mp3: Path,
    ffmpeg_binary: str = "ffmpeg",
) -> None:
    import subprocess
    import tempfile

    pcm_or_wav = synthesize_speech_to_wav_bytes(
        client,
        model=tts_model,
        voice_name=voice_name,
        prompt_text=tts_prompt,
    )
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    # API returns raw PCM s16le mono 24kHz per Google docs
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = Path(tmp.name)
    try:
        wav_bytes = _pcm_to_wav_bytes(pcm_or_wav)
        wav_path.write_bytes(wav_bytes)
        cmd = [
            ffmpeg_binary,
            "-y",
            "-i",
            str(wav_path),
            "-codec:a",
            "libmp3lame",
            "-qscale:a",
            "2",
            str(out_mp3),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed converting TTS WAV to MP3 (exit {proc.returncode}). "
                f"stderr: {proc.stderr.strip() or proc.stdout.strip()}"
            )
    finally:
        if wav_path.is_file():
            wav_path.unlink(missing_ok=True)
