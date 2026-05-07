"""Rasterize lecture PDF to ordered slide PNGs."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

from lecture_agents import config, logging_utils, paths as paths_mod, validators


def rasterize_pdf_to_project(
    pdf_file: Path,
    project_dir: Path,
    *,
    zoom: float | None = None,
) -> list[Path]:
    """
    Rasterize the lecture deck PDF (default: awesome-o/Lecture_17_AI_screenplays.pdf)
    into ``project_dir/slide_images/slide_XXX.png``.
    """
    pdf = pdf_file.resolve()
    validators.validate_file_exists(
        pdf,
        context=(
            "Place Lecture_17_AI_screenplays.pdf in the awesome-o repo root next to "
            "run_lecture_pipeline.py, or set LECTURE_PDF_PATH / pass --pdf."
        ),
    )

    out_dir = paths_mod.slide_images_dir(project_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(pdf))
    if doc.page_count == 0:
        doc.close()
        raise ValueError("PDF has zero pages.")

    if zoom is None:
        zoom = config.PDF_RASTER_ZOOM

    written: list[Path] = []
    mat = fitz.Matrix(zoom, zoom)
    total = doc.page_count
    for i in range(doc.page_count):
        page = doc.load_page(i)
        # Use full MediaBox so titles/footers are not clipped by a tight CropBox
        clip = fitz.Rect(page.mediabox)
        pix = page.get_pixmap(matrix=mat, clip=clip, alpha=False, annots=False)
        logging_utils.log_step_progress(f"Rasterizing slide {i + 1} of {total}...")
        name = f"slide_{i + 1:03d}.png"
        dest = out_dir / name
        pix.save(dest.as_posix())
        written.append(dest)

    doc.close()
    logging_utils.log_step_progress(
        f"All {total} slides rasterized; full page content preserved (PDF MediaBox, no CropBox trim).",
    )
    return written
