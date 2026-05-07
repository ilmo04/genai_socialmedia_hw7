"""Constants for the lecture pipeline (paths, models, media)."""

from __future__ import annotations

import os

# Input assets (repo root = directory containing run_lecture_pipeline.py, i.e. awesome-o/)
LECTURE_TRANSCRIPT_FILENAME = "lecture_transcript.txt"
# Canonical lecture deck for slide_descriptions (same folder as the runner):
# awesome-o/Lecture_17_AI_screenplays.pdf
LECTURE_PDF_FILENAME = "Lecture_17_AI_screenplays.pdf"
# Optional full path override (otherwise repo_root / LECTURE_PDF_FILENAME)
LECTURE_PDF_PATH_ENV = "LECTURE_PDF_PATH"

# Outputs
STYLE_JSON_FILENAME = "style.json"
SLIDE_DESCRIPTION_JSON = "slide_description.json"
PREMISE_JSON = "premise.json"
ARC_JSON = "arc.json"
SEQUENCE_JSON = "sequence.json"
NARRATION_JSON = "slide_description_narration.json"
FINAL_VIDEO_FILENAME = "Lecture_17_AI_screenplays.mp4"

# Directories (under project)
SLIDE_IMAGES_SUBDIR = "slide_images"
AUDIO_SUBDIR = "audio"

# State file at repo root (points to active project folder)
PIPELINE_STATE_FILENAME = ".lecture_pipeline_state.json"

# Gemini
DEFAULT_GEMINI_MODEL = os.environ.get("LECTURE_GEMINI_MODEL", "gemini-2.5-flash")
DEFAULT_TTS_MODEL = os.environ.get("LECTURE_TTS_MODEL", "gemini-2.5-flash-preview-tts")
DEFAULT_TTS_VOICE = os.environ.get("LECTURE_TTS_VOICE", "Charon")

# Narration target duration (seconds)
NARRATION_SECONDS_MIN = 12
NARRATION_SECONDS_MAX = 20

# Video
VIDEO_FPS = 30
VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
# Veo (Gemini Developer API) for animated opening; override if your project uses another ID
DEFAULT_VEO_MODEL = os.environ.get("LECTURE_VEO_MODEL", "veo-2.0-generate-001")
# Max wait for async Veo job (seconds)
VEO_INTRO_POLL_TIMEOUT_SEC = int(os.environ.get("LECTURE_VEO_TIMEOUT_SEC", "600"))
VEO_INTRO_POLL_INTERVAL_SEC = 15
# PDF rasterization scale (higher = sharper text; larger files)
PDF_RASTER_ZOOM = float(os.environ.get("LECTURE_PDF_RASTER_ZOOM", "2.5"))

# API key env names (same as Awesome-O)
GEMINI_KEY_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
