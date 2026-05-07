"""Assemble slide images + per-slide audio into one MP4 (fit inside frame; optional Veo opening)."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from google.genai import types

from lecture_agents import config, json_utils, logging_utils, model_utils, paths as paths_mod, validators


def _require_tool(name: str) -> None:
    if not shutil.which(name):
        raise RuntimeError(
            f"{name} not found on PATH. Install ffmpeg (includes ffprobe) and retry."
        )


def _probe_duration_seconds(media_path: Path, ffprobe: str) -> float:
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffprobe failed for {media_path}: {proc.stderr.strip() or proc.stdout.strip()}"
        )
    line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    try:
        return float(line)
    except ValueError as e:
        raise RuntimeError(f"ffprobe returned non-numeric duration for {media_path}: {line!r}") from e


def _vf_scale_pad_fps(w: int, h: int, fps: int) -> str:
    """Scale to fit inside WxH, pad with black; preserve full slide (no crop)."""
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"setsar=1,fps={fps},format=yuv420p"
    )


def _run_static_slide_segment(
    *,
    image: Path,
    audio: Path,
    out_mp4: Path,
    ffmpeg: str,
    width: int,
    height: int,
    fps: int,
) -> None:
    vf = _vf_scale_pad_fps(width, height, fps)
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-loop",
        "1",
        "-framerate",
        "1",
        "-i",
        str(image),
        "-i",
        str(audio),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg slide segment failed for {image.name}: {proc.stderr.strip() or proc.stdout.strip()}"
        )


def _slide1_text_context(project_dir: Path) -> str:
    path = paths_mod.slide_description_json(project_dir)
    if not path.is_file():
        return "an academic lecture on AI and screenplays"
    try:
        doc = json_utils.read_json(path)
        slides = doc.get("slides")
        if isinstance(slides, list) and slides:
            s0 = slides[0]
            parts = []
            for key in ("concise_description", "visible_text", "pedagogical_role"):
                v = s0.get(key)
                if isinstance(v, str) and v.strip():
                    parts.append(v.strip()[:500])
            if parts:
                return " ".join(parts)
    except (OSError, ValueError, json.JSONDecodeError, TypeError):
        pass
    return "an academic lecture on AI and screenplays"


def _generate_veo_opening_intro(
    *,
    client: object,
    slide1_png: Path,
    project_dir: Path,
    out_mp4: Path,
    model: str,
) -> None:
    ctx = _slide1_text_context(project_dir)
    prompt = (
        "Subtle, professional academic lecture opening: slow gentle motion, soft lighting drift, "
        "minimal and calm - no flashy or cinematic effects. "
        "The motion should feel appropriate for a university classroom recording. "
        f"Visual theme aligned with this first slide content: {ctx}"
    )
    try:
        operation = client.models.generate_videos(
            model=model,
            source=types.GenerateVideosSource(
                prompt=prompt,
                image=types.Image.from_file(location=str(slide1_png.resolve())),
            ),
            config=types.GenerateVideosConfig(
                number_of_videos=1,
                aspect_ratio="16:9",
                duration_seconds=6,
            ),
        )
    except Exception as e:
        raise RuntimeError(
            "Animated opening intro failed: could not start Veo video generation. "
            "Confirm your API key has Veo access and LECTURE_VEO_MODEL is valid. "
            f"Detail: {e}"
        ) from e

    deadline = time.monotonic() + config.VEO_INTRO_POLL_TIMEOUT_SEC
    while True:
        if operation.done is True:
            break
        if time.monotonic() > deadline:
            raise RuntimeError(
                "Animated opening intro failed: Veo generation timed out. "
                f"Increase LECTURE_VEO_TIMEOUT_SEC (current limit {config.VEO_INTRO_POLL_TIMEOUT_SEC}s) or retry later."
            )
        time.sleep(config.VEO_INTRO_POLL_INTERVAL_SEC)
        try:
            operation = client.operations.get(operation=operation)
        except Exception as e:
            raise RuntimeError(
                f"Animated opening intro failed while polling Veo operation: {e}"
            ) from e

    if operation.error:
        raise RuntimeError(
            f"Animated opening intro failed: Veo reported an error: {operation.error}"
        )
    result = operation.result or operation.response
    if not result or not result.generated_videos:
        raise RuntimeError(
            "Animated opening intro failed: Veo returned no video. Try again or use --no-animated-intro."
        )
    video = result.generated_videos[0].video
    if video is None:
        raise RuntimeError("Animated opening intro failed: empty video object from Veo.")

    try:
        client.files.download(file=video)
    except Exception as e:
        raise RuntimeError(
            "Animated opening intro failed: could not download the generated video from Google. "
            f"Detail: {e}"
        ) from e

    if not video.video_bytes:
        raise RuntimeError(
            "Animated opening intro failed: downloaded video has no data. "
            "Try --no-animated-intro to build the lecture without Veo."
        )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    out_mp4.write_bytes(video.video_bytes)


def _mux_opening_segment_with_intro(
    *,
    intro_mp4: Path,
    slide1_png: Path,
    audio_mp3: Path,
    out_mp4: Path,
    ffmpeg: str,
    ffprobe: str,
    width: int,
    height: int,
    fps: int,
) -> None:
    da = _probe_duration_seconds(audio_mp3, ffprobe)
    di = _probe_duration_seconds(intro_mp4, ffprobe)
    vf_base = _vf_scale_pad_fps(width, height, fps)

    if di >= da:
        flt = (
            f"[0:v]{vf_base},trim=duration={da},setpts=PTS-STARTPTS[v]"
        )
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(intro_mp4),
            "-i",
            str(audio_mp3),
            "-filter_complex",
            flt,
            "-map",
            "[v]",
            "-map",
            "1:a",
            "-t",
            f"{da:.6f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_mp4),
        ]
    else:
        rem = da - di
        flt = (
            f"[0:v]{vf_base},trim=duration={di},setpts=PTS-STARTPTS[v0];"
            f"[1:v]{vf_base},trim=duration={rem},setpts=PTS-STARTPTS[v1];"
            f"[v0][v1]concat=n=2:v=1:a=0[outv]"
        )
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(intro_mp4),
            "-loop",
            "1",
            "-framerate",
            "1",
            "-i",
            str(slide1_png),
            "-i",
            str(audio_mp3),
            "-filter_complex",
            flt,
            "-map",
            "[outv]",
            "-map",
            "2:a",
            "-t",
            f"{da:.6f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_mp4),
        ]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            "Opening segment mux failed (ffmpeg). The intro clip could not be aligned with slide 1 audio. "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )


def _concat_segments(list_file: Path, final_out: Path, ffmpeg: str) -> None:
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-c",
        "copy",
        str(final_out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg concat failed: {proc.stderr.strip() or proc.stdout.strip()}"
        )


def run_video(
    project_dir: Path,
    *,
    ffmpeg_binary: str = "ffmpeg",
    ffprobe_binary: str = "ffprobe",
    animated_intro: bool = True,
) -> Path:
    _require_tool(ffmpeg_binary)
    _require_tool(ffprobe_binary)

    images = paths_mod.list_slide_image_paths(project_dir)
    if not images:
        raise FileNotFoundError(
            f"No slide images in {paths_mod.slide_images_dir(project_dir)}. "
            "Run --step slide_descriptions first."
        )

    audio_dir = project_dir / config.AUDIO_SUBDIR
    validators.validate_directory(audio_dir, context="Run --step audio first.")

    pairs: list[tuple[Path, Path]] = []
    for img in images:
        name = img.stem
        if not name.startswith("slide_"):
            raise ValueError(f"Unexpected slide image name: {img.name}")
        mp3 = audio_dir / f"{name}.mp3"
        validators.validate_file_exists(mp3, context=f"Missing audio for {img.name}. Run --step audio.")
        pairs.append((img, mp3))

    w, h, fps = config.VIDEO_WIDTH, config.VIDEO_HEIGHT, config.VIDEO_FPS

    logging_utils.log_step_progress(
        f"Building {len(pairs)} video segments. "
        f"Slide framing: full image scaled to fit inside {w}x{h} with padding (no cropping).",
    )

    tmpdir = Path(tempfile.mkdtemp(prefix="lecture_video_"))
    try:
        segments: list[Path] = []
        for i, (img, aud) in enumerate(pairs):
            dur = _probe_duration_seconds(aud, ffprobe_binary)
            is_first = i == 0

            if is_first and animated_intro:
                logging_utils.log_step_progress("Generating animated opening intro...")
                intro_path = tmpdir / "opening_veo.mp4"
                seg_path = tmpdir / f"seg_{i:04d}.mp4"
                client = model_utils.get_client()
                _generate_veo_opening_intro(
                    client=client,
                    slide1_png=img,
                    project_dir=project_dir,
                    out_mp4=intro_path,
                    model=config.DEFAULT_VEO_MODEL,
                )
                logging_utils.log_step_progress("Opening intro clip created successfully.")
                _mux_opening_segment_with_intro(
                    intro_mp4=intro_path,
                    slide1_png=img,
                    audio_mp3=aud,
                    out_mp4=seg_path,
                    ffmpeg=ffmpeg_binary,
                    ffprobe=ffprobe_binary,
                    width=w,
                    height=h,
                    fps=fps,
                )
                logging_utils.log_step_progress(
                    f"Opening segment {i + 1} of {len(pairs)} ready (animated intro + audio {dur:.1f}s). "
                    "Slide framing preserved for any static tail."
                )
            else:
                logging_utils.log_step_progress(
                    f"Encoding video segment {i + 1} of {len(pairs)} ({img.name}, audio {dur:.1f}s)...",
                )
                seg_path = tmpdir / f"seg_{i:04d}.mp4"
                _run_static_slide_segment(
                    image=img,
                    audio=aud,
                    out_mp4=seg_path,
                    ffmpeg=ffmpeg_binary,
                    width=w,
                    height=h,
                    fps=fps,
                )
                logging_utils.log_step_progress(
                    f"Slide framing preserved successfully for segment {i + 1} of {len(pairs)}."
                )

            segments.append(seg_path)

        list_path = tmpdir / "concat_list.txt"
        lines = []
        for seg in segments:
            p = seg.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{p}'")
        list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        final_path = paths_mod.final_video_path(project_dir)
        logging_utils.log_step_progress("Concatenating segments into final MP4...")
        _concat_segments(list_path, final_path, ffmpeg_binary)
        validators.validate_file_exists(final_path, context="Final encode")
        return final_path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
