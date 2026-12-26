"""
Page recognition for the browser build.

Runs the engine in this same Python
process (browsers have no subprocesses) and reports progress staff by staff.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
import os
from pathlib import Path
from typing import Any

import cv2
import notesight_host as host
import numpy as np

from app.services.score_layout import PageLayout


@dataclass(frozen=True)
class PageRecognition(os.PathLike[str]):
    """Result of OMR on one page: the MusicXML file and the staff layout it was read from."""

    xml_path: Path
    layout: PageLayout = field(default_factory=PageLayout)

    def __fspath__(self) -> str:
        return str(self.xml_path)


_progress = {"done": 0, "total": 0}


def _report_staff_progress() -> None:
    import homr.staff_parsing as staff_parsing
    from homr.transformer.staff2score import Staff2Score

    group_staffs = staff_parsing._ensure_same_number_of_staffs
    read_staff = Staff2Score.predict

    def _group_staffs(*args: Any, **kwargs: Any) -> Any:
        systems = group_staffs(*args, **kwargs)
        _progress.update(done=0, total=sum(len(system.staffs) for system in systems))
        return systems

    def _read_staff(self: Any, *args: Any, **kwargs: Any) -> Any:
        host.progress("reading", _progress["done"], _progress["total"])
        symbols = read_staff(self, *args, **kwargs)
        _progress["done"] += 1
        return symbols

    staff_parsing._ensure_same_number_of_staffs = _group_staffs
    Staff2Score.predict = _read_staff


def _find_staves_in_less_memory() -> None:
    """
    homr's steps from page file to staff positions, with the same results. Differences:

    - It looks at one tile of the page at a time instead of 8.
    - Pages, tiles and masks are bytes from start to end, and exist once.
    - The page in color, which homr only keeps to draw debug images on, is dropped early.
    """
    import homr.main as homr_main
    from homr import color_adjust, noise_filtering
    from homr.debug import Debug
    from homr.model import InputPredictions
    from homr.resize import calc_target_image_size
    from homr.segmentation import inference_segnet as segnet
    from notesight_omr_engine.patches import BLANK_TILE_CONTRAST
    from PIL import Image

    no_image = np.zeros((1, 1, 3), dtype=np.uint8)

    def _resize(image: np.ndarray) -> np.ndarray:
        """homr's resize_image one color at a time: Pillow needs 4 bytes per pixel for all three."""
        size = calc_target_image_size(image.shape[1], image.shape[0])
        if size == (image.shape[1], image.shape[0]):
            return image
        resized = np.empty((size[1], size[0], 3), dtype=np.uint8)
        for color in range(3):
            resized[:, :, color] = Image.fromarray(image[:, :, color]).resize(size, Image.Resampling.BICUBIC)
        return resized

    def _find_symbols(page: np.ndarray, size: int = 320) -> np.ndarray:
        """What is on each pixel of the page: 0 for paper, 1 to 5 for the kinds of symbols."""
        model = segnet.Segnet(False)
        height, width = page.shape
        colors = np.broadcast_to(page, (3, height, width))
        # Tiles overlap at the edges of the page, where homr takes the average, rounded down
        total = np.zeros((height, width), dtype=np.uint8)
        tiles = np.zeros((height, width), dtype=np.uint8)
        for y in range(0, height, size):
            for x in range(0, width, size):
                top, left = min(y, height - size), min(x, width - size)
                area = (slice(max(top, 0), y + size), slice(max(left, 0), x + size))
                tiles[area] += 1
                tile = segnet.extract_patch(colors, top, left, size)
                # Empty paper. notesight_omr_engine skips it too, but answers with scores
                if np.ptp(tile) < BLANK_TILE_CONTRAST:
                    continue
                # The model returns the best kind itself (scripts/lighter_models.py)
                kinds = model.run(tile[None])[0]
                rows, columns = total[area].shape
                total[area] += kinds[:rows, :columns]
        return total // tiles

    def _load_and_preprocess(
        image_path: str, enable_debug: bool, enable_cache: bool, segnet_use_gpu: bool
    ) -> tuple[InputPredictions, Debug]:
        # By name, because notesight_omr_engine replaces autocrop to record what it cuts off
        page = color_adjust.apply_clahe(_resize(homr_main.autocrop(cv2.imread(image_path))))
        symbols = _find_symbols(page)
        stems_rest, notehead, clefs_keys, staff, others = ((symbols == kind).astype(np.uint8) for kind in range(1, 6))
        found = InputPredictions(
            original=no_image,
            preprocessed=page,
            notehead=notehead,
            symbols=others,
            staff=staff,
            clefs_keys=clefs_keys,
            stems_rest=stems_rest,
        )
        debug = Debug(no_image, image_path, False)
        clean = _clean_areas(staff)
        if clean is not None:
            for mask in (page, notehead, others, staff, clefs_keys, stems_rest):
                mask[clean == 0] = 0
        found.staff = homr_main.make_lines_stronger(staff, (1, 2))
        return found, debug

    def _clean_areas(staff: np.ndarray) -> np.ndarray | None:
        """homr's create_noise_grid without the picture of its result."""
        rows, columns = staff.shape[0] // 20, staff.shape[1] // 20
        grid = noise_filtering.create_grid(255 * staff, rows, columns)
        mask = np.zeros(staff.shape, dtype=np.uint8)
        filtered, total = noise_filtering.apply_noise_filter(grid, mask, no_image.copy(), rows, columns)
        return noise_filtering.handle_filter_results(filtered, total, mask)

    homr_main.load_and_preprocess_predictions = _load_and_preprocess
    Debug.write_teaser = lambda *_args: None


@cache
def _prepare_engine() -> None:
    _report_staff_progress()
    _find_staves_in_less_memory()


def recognize_page(image_path: Path) -> PageRecognition:
    """Read the music on one page image."""
    from homr import staff_parsing_tromr
    from notesight_omr_engine.runner import transcribe_image

    _prepare_engine()
    host.progress("staves", 0, 0)
    xml_path = transcribe_image(image_path, detect_title=False)
    # Unload the note-reading models: reading the text comes next and needs the memory
    staff_parsing_tromr.inference = None
    return PageRecognition(xml_path=xml_path, layout=PageLayout.load(image_path.with_suffix(".layout.json")))
