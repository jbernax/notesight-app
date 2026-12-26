"""Entry point of the browser build: one score in, one MusicXML out, nothing kept."""

from __future__ import annotations

import gc
import json
import logging
from pathlib import Path
import shutil
import warnings

import cv2
import notesight_host as host
import numpy as np

warnings.simplefilter("ignore")
logging.disable(logging.WARNING)

WORK_DIR = Path("/work")


def _use_bundled_text_models() -> None:
    """RapidOCR verifies and, if needed, downloads its models; here they come with the page."""
    from rapidocr.utils.download_file import DownloadFile

    DownloadFile.run = classmethod(lambda cls, params: None)


def _read_text_in_less_memory() -> None:
    """
    RapidOCR with the same result. It opens the page with Pillow, which takes three copies, keeps
    it in color and full size after scaling it down, and turns it into 4-byte numbers, which the
    model now does itself (scripts/lighter_models.py).
    """
    from rapidocr import RapidOCR
    from rapidocr.ch_ppocr_det.utils import DetPreProcess

    from app.services import page_text

    read_text = page_text._ocr_image
    scale_down = RapidOCR.preprocess_img
    waiting: list[np.ndarray] = []

    def _read_text(image: str) -> object:
        host.progress("text", 0, 0)
        # Objects that refer to each other, left from reading the notes, would stay until much later
        gc.collect()
        # Gray unless the page has colors
        page = cv2.imread(image, cv2.IMREAD_UNCHANGED)
        waiting.append(page)
        # Has the size of the page but takes no memory: RapidOCR only asks for the size later on
        stand_in = np.broadcast_to(np.uint8(0), (*page.shape[:2], 3))
        del page
        try:
            return read_text(stand_in)
        finally:
            waiting.clear()
            # Unload the text models too, so that every page starts with the memory free
            page_text._ocr_engine = None

    def _scale_down(self: RapidOCR, _stand_in: np.ndarray) -> tuple[np.ndarray, dict]:
        page, record = scale_down(self, waiting.pop())
        return cv2.cvtColor(page, cv2.COLOR_GRAY2BGR) if page.ndim == 2 else page, record

    def _prepare(self: DetPreProcess, image: np.ndarray) -> np.ndarray | None:
        if {*self.mean, *self.std} != {0.5}:
            raise ValueError("The model was prepared for another RapidOCR configuration")
        scaled = self.resize(image)
        return None if scaled is None else np.ascontiguousarray(self.permute(scaled))[None]

    page_text._ocr_image = _read_text
    RapidOCR.preprocess_img = _scale_down
    DetPreProcess.__call__ = _prepare


class _BestCharacters:
    """What RapidOCR asks of the scores of all characters, when the model only returns the best one."""

    def __init__(self, best: np.ndarray) -> None:
        self._best = best

    def argmax(self, axis: int) -> np.ndarray:
        return self._best[:, :, 0].astype(np.int64)

    def max(self, axis: int) -> np.ndarray:
        return self._best[:, :, 1]


def _read_best_characters() -> None:
    from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode

    decode = CTCLabelDecode.__call__
    CTCLabelDecode.__call__ = lambda self, best, *args, **kwargs: decode(self, _BestCharacters(best), *args, **kwargs)


def _render_pdf_in_gray() -> None:
    from app.services import preprocessor

    preprocessor._render_page_gray = lambda page, scale: page.render_gray(scale)


def _drop_loaded_library() -> None:
    """Files here live in memory. OpenCV's 26 MB are no longer needed once it is imported."""
    package = Path(cv2.__file__).parent
    for file in [*package.glob("*.so"), *package.glob("data/*.xml")]:
        file.unlink()


_use_bundled_text_models()
_read_text_in_less_memory()
_read_best_characters()
_render_pdf_in_gray()
_drop_loaded_library()


def transcribe(source_name: str) -> str:
    """Transcribe /work/<source_name>. Returns a JSON summary; files stay in /work until cleared."""
    from app.services.score_pipeline import transcribe_score

    host.progress("opening", 0, 0)
    result = transcribe_score(
        WORK_DIR / source_name,
        WORK_DIR / "score.musicxml",
        WORK_DIR / "job",
        on_progress=lambda done, total: host.progress("page", done, total),
    )
    pages = [WORK_DIR / "job" / "pages" / f"page_{n}.png" for n in range(1, result.total_extracted_pages + 1)]
    return json.dumps(
        {
            "musicxml": result.xml_path.read_text(encoding="utf-8"),
            "pages": [str(p) for p in pages],
            "musicPages": result.page_count,
            "skippedPages": [p["page"] for p in result.skipped_pages],
        }
    )


def clear() -> None:
    """Forget the score: remove the upload, the page images and the result."""
    from app.services import page_text

    page_text._ocr_page_file.cache_clear()
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    WORK_DIR.mkdir()
