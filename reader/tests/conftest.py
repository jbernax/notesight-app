import cv2
import numpy as np
import pytest


@pytest.fixture
def degraded_scan_page():
    """A drawn stand-in for a tilted, washed-out photocopy: A4 at 300 dpi, nine light gray staves, noise."""
    rng = np.random.default_rng(7)
    img = np.full((3508, 2480), 255, dtype=np.uint8)
    for top in range(500, 3200, 330):
        for i in range(5):
            cv2.line(img, (180, top + i * 24), (2300, top + i * 24), 175, 2)
        for x in range(320, 2250, 140):
            y = top + int(rng.integers(0, 5)) * 12
            cv2.ellipse(img, (x, y), (15, 11), -20, 0, 360, 110, -1)
            cv2.line(img, (x + 14, y), (x + 14, y - 80), 130, 3)
    cv2.putText(img, "Doo doot doo", (300, 3350), cv2.FONT_HERSHEY_SIMPLEX, 3, 120, 4)

    noisy = np.clip(img.astype(np.float32) + rng.normal(0, 12, img.shape), 0, 255).astype(np.uint8)
    h, w = noisy.shape
    turn = cv2.getRotationMatrix2D((w / 2, h / 2), -4.6, 1.0)
    return cv2.cvtColor(cv2.warpAffine(noisy, turn, (w, h), borderValue=255), cv2.COLOR_GRAY2BGR)
