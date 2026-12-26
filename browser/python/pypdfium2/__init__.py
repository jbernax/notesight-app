"""
Stand-in for `pypdfium2` with the part of its API the pipeline uses.

It drives the same PDF engine (PDFium), compiled to WebAssembly (src/engine/pdf.ts), with the
same rendering defaults, so pages come out as they do with the real package.
"""

from __future__ import annotations

from collections.abc import Iterator
import math
from pathlib import Path
from typing import Any

import cv2
import notesight_host as host
import numpy as np
from pyodide.ffi import to_js

from pypdfium2.raw import FPDF_PAGEOBJ_PATH


STRIP_ROWS = 512


class PdfiumError(RuntimeError):
    pass


class PdfTextPage:
    def __init__(self, page: Any) -> None:
        text = host.pdf.text(page)
        self._text = text.utf16.to_bytes().decode("utf-16-le", errors="ignore")
        self._boxes = np.frombuffer(text.boxes.to_bytes(), dtype=np.float64).reshape(-1, 4)

    def get_text_range(self) -> str:
        return self._text

    def get_charbox(self, index: int) -> tuple[float, float, float, float]:
        """Left, bottom, right and top of a character, in PDF points."""
        box = self._boxes[index]
        if np.isnan(box[0]):
            raise PdfiumError("Failed to get charbox.")
        return tuple(float(v) for v in box)  # type: ignore[return-value]

    def close(self) -> None:
        pass


class PdfPathObject:
    type = FPDF_PAGEOBJ_PATH

    def __init__(self, bounds: np.ndarray) -> None:
        self._bounds = bounds

    def get_bounds(self) -> tuple[float, float, float, float]:
        return tuple(float(v) for v in self._bounds)  # type: ignore[return-value]


class PdfPage:
    def __init__(self, document: PdfDocument, index: int, raw: Any) -> None:
        self._document = document
        self._index = index
        self._raw = raw

    def get_size(self) -> tuple[float, float]:
        width, height = host.pdf.size(self._raw).to_py()
        return width, height

    def render_gray(self, scale: float) -> np.ndarray:
        """
        Same as rendering in color and converting the result to gray, without a copy of the page in
        color, which takes 100 MB for A4 at 600 DPI.
        """
        width, height = (math.ceil(side * scale) for side in self.get_size())
        self._document.start_drawing()
        host.drawPage(self._index, width, height)
        gray = np.empty((height, width), dtype=np.uint8)
        for top in range(0, height, STRIP_ROWS):
            bottom = min(height, top + STRIP_ROWS)
            pixels = np.frombuffer(host.drawnRows(top, bottom).to_bytes(), dtype=np.uint8)
            gray[top:bottom] = cv2.cvtColor(pixels.reshape(-1, width, 3), cv2.COLOR_BGR2GRAY)
        return gray

    def get_textpage(self) -> PdfTextPage:
        return PdfTextPage(self._raw)

    def get_objects(self, filter: list[int]) -> Iterator[PdfPathObject]:
        if filter != [FPDF_PAGEOBJ_PATH]:
            raise NotImplementedError("Only path objects can be listed in the browser build")
        for bounds in np.frombuffer(host.pdf.pathBounds(self._raw).to_bytes(), dtype=np.float32).reshape(-1, 4):
            yield PdfPathObject(bounds)

    def close(self) -> None:
        host.pdf.closePage(self._raw)


class PdfDocument:
    def __init__(self, path: str) -> None:
        self._path = path
        self._drawing = False
        self._raw = host.pdf.open(to_js(Path(path).read_bytes()))
        if not self._raw:
            raise PdfiumError("Failed to load document (it may be damaged or password-protected).")

    def __len__(self) -> int:
        return int(host.pdf.pageCount(self._raw))

    def __getitem__(self, index: int) -> PdfPage:
        page = host.pdf.openPage(self._raw, index)
        if not page:
            raise PdfiumError("Failed to load page.")
        return PdfPage(self, index, page)

    def start_drawing(self) -> None:
        """Pages are drawn by a worker of their own, which gives the memory back when it stops."""
        if not self._drawing:
            host.startDrawing(to_js(Path(self._path).read_bytes()))
            self._drawing = True

    def close(self) -> None:
        host.pdf.close(self._raw)
        if self._drawing:
            host.stopDrawing()
            self._drawing = False
