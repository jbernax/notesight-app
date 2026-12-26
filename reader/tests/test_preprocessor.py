import pymupdf
import pytest
from pathlib import Path
from PIL import Image

from app.services.preprocessor import extract_score_pages


def test_extract_score_pages_from_image(tmp_path: Path):
    """Test extracting pages from a single image file normalizes to PNG."""
    input_image_path = tmp_path / "original_score.jpg"
    image = Image.new("RGB", (200, 300), color="white")
    image.save(input_image_path, "JPEG")

    output_dir = tmp_path / "extracted_pages"
    pages = extract_score_pages(input_image_path, output_dir)

    assert len(pages) == 1
    assert pages[0].exists()
    assert pages[0].suffix == ".png"

    # Verify readable image
    with Image.open(pages[0]) as img:
        assert img.size == (200, 300)


def test_extract_score_pages_from_multipage_pdf(tmp_path: Path):
    """Test extracting pages from a 2-page PDF produces 2 PNG images."""
    pdf_path = tmp_path / "multipage_score.pdf"
    doc = pymupdf.open()

    # Create 2 pages with dummy text
    for i in range(2):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 50), f"Staff page {i + 1}")
    doc.save(pdf_path)
    doc.close()

    output_dir = tmp_path / "pdf_extracted"
    pages = extract_score_pages(pdf_path, output_dir)

    assert len(pages) == 2
    for page_path in pages:
        assert page_path.exists()
        assert page_path.suffix == ".png"
        with Image.open(page_path) as img:
            assert img.width > 0 and img.height > 0


def test_extract_score_pages_unsupported_format(tmp_path: Path):
    """Test that unsupported formats raise a ValueError."""
    bad_file = tmp_path / "test.txt"
    bad_file.write_text("not a score")

    with pytest.raises(ValueError, match="Unsupported file format"):
        extract_score_pages(bad_file, tmp_path / "out")


def test_detect_staff_skew_angle_and_deskew(tmp_path: Path):
    """Test detecting staff line angles on synthetic skewed lines and correcting."""
    import cv2
    import numpy as np
    from app.services.preprocessor import detect_staff_skew_angle, deskew_image

    # Create 400x400 white canvas
    img = np.full((400, 400, 3), 255, dtype=np.uint8)
    # Draw 5 horizontal staff lines
    for y in [100, 120, 140, 160, 180]:
        cv2.line(img, (50, y), (350, y), (0, 0, 0), thickness=2)

    # Initially horizontal -> skew angle ~ 0.0
    zero_angle = detect_staff_skew_angle(img)
    assert abs(zero_angle) < 0.5

    # Rotate by 4.0 degrees
    center = (200, 200)
    rot_mat = cv2.getRotationMatrix2D(center, 4.0, 1.0)
    skewed = cv2.warpAffine(img, rot_mat, (400, 400), borderValue=(255, 255, 255))

    detected_angle = detect_staff_skew_angle(skewed)
    # OpenCV rotation of +4 deg is counter-clockwise -> line angle ~ -4.0 deg
    assert abs(abs(detected_angle) - 4.0) < 1.0

    deskewed = deskew_image(skewed, detected_angle)
    assert deskewed.shape == (400, 400, 3)


def test_normalize_illumination_clean_safeguard():
    """Test that clean digital scan images bypass heavy illumination modifications."""
    import numpy as np
    from app.services.preprocessor import normalize_illumination

    # Uniform clean white background with black text
    clean_img = np.full((200, 200, 3), 255, dtype=np.uint8)
    clean_img[90:110, 50:150] = 0

    res = normalize_illumination(clean_img)
    # Safeguard should return exact same image
    np.testing.assert_array_equal(res, clean_img)


def test_crop_page_borders():
    """Test detecting and cropping dark scanner margins."""
    import numpy as np
    from app.services.preprocessor import crop_page_borders

    # 300x300 image with black outer borders (width 40px) and white center
    img = np.full((300, 300, 3), 0, dtype=np.uint8)
    img[40:260, 40:260] = 255

    cropped = crop_page_borders(img, padding=10)
    # Cropped height and width should be smaller than 300
    assert cropped.shape[0] < 300
    assert cropped.shape[1] < 300
    assert cropped.shape[0] >= 200
    assert cropped.shape[1] >= 200


def test_preprocess_image_for_omr_pipeline(tmp_path: Path):
    """Test end-to-end preprocess_image_for_omr pipeline."""
    import cv2
    import numpy as np
    from app.services.preprocessor import preprocess_image_for_omr

    img_path = tmp_path / "page_raw.png"
    out_path = tmp_path / "page_enhanced.png"

    img = np.full((300, 300, 3), 255, dtype=np.uint8)
    # Draw 5 staff lines
    for y in [80, 100, 120, 140, 160]:
        cv2.line(img, (40, y), (260, y), (0, 0, 0), thickness=2)
    cv2.imwrite(str(img_path), img)

    saved_path, telemetry = preprocess_image_for_omr(img_path, out_path)
    assert saved_path == out_path
    assert out_path.exists()
    assert telemetry["preprocessed"] is True
    assert "skew_angle" in telemetry


def test_classify_score_page_music_score():
    """Synthesized 5-line staff pattern is classified as PageType.MUSIC_SCORE."""
    import cv2
    import numpy as np
    from app.services.preprocessor import PageType, classify_score_page

    img = np.full((600, 600, 3), 255, dtype=np.uint8)
    # Draw two systems of 5 staff lines with standard 15px spacing
    for start_y in [120, 300]:
        for i in range(5):
            y = start_y + (i * 15)
            cv2.line(img, (80, y), (520, y), (0, 0, 0), thickness=2)

    page_type, telemetry = classify_score_page(img, dpi=300)
    assert page_type == PageType.MUSIC_SCORE
    assert telemetry["is_score"] is True
    assert telemetry["staff_clusters"] >= 1


def test_classify_score_page_blank():
    """Completely blank page is classified as PageType.BLANK."""
    import numpy as np
    from app.services.preprocessor import PageType, classify_score_page

    blank_img = np.full((500, 500, 3), 255, dtype=np.uint8)
    page_type, telemetry = classify_score_page(blank_img)
    assert page_type == PageType.BLANK
    assert telemetry["is_score"] is False


def test_classify_score_page_cover_or_title():
    """Page with large text block and no 5-line staff clusters is classified as COVER_OR_TITLE."""
    import cv2
    import numpy as np
    from app.services.preprocessor import PageType, classify_score_page

    img = np.full((800, 600, 3), 255, dtype=np.uint8)
    # Draw title text block without staves
    cv2.putText(img, "SONG TITLE", (150, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    cv2.putText(img, "Words and Music by Composer", (100, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    cv2.putText(img, "Arranged by Arranger", (130, 360), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    cv2.putText(img, "Publisher Logo & Notice", (120, 650), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)

    page_type, telemetry = classify_score_page(img, dpi=300)
    assert page_type == PageType.COVER_OR_TITLE
    assert telemetry["is_score"] is False


def test_normalize_illumination_gradient_flattening():
    """Macro-scale normalization flattens lighting gradients across the image."""
    import cv2
    import numpy as np
    from app.services.preprocessor import normalize_illumination

    h, w = 400, 400
    # Simulate non-uniform yellowing/shading: center is 240, corners drop to 160
    y, x = np.ogrid[:h, :w]
    dist_from_center = np.sqrt((x - w/2)**2 + (y - h/2)**2) / np.sqrt((w/2)**2 + (h/2)**2)
    bg = 240 - (80 * dist_from_center).astype(np.uint8)
    img = bg.copy()

    # Draw dark staff lines on top of the shaded background
    for line_y in [140, 160, 180, 200, 220]:
        cv2.line(img, (50, line_y), (350, line_y), 20, thickness=2)

    norm = normalize_illumination(img)

    # Shaded corners should now be lifted close to 255
    corner_val = int(norm[20, 20])
    center_bg_val = int(norm[80, 200])
    assert corner_val >= 220
    assert abs(corner_val - center_bg_val) < 25

    # Dark lines should remain dark
    line_val = int(norm[200, 200])
    assert line_val < 80




def _draw_faint_a4_score_page(gray_value: int = 170):
    """Synthesize an A4 @ 300 dpi page with 4 faint 5-line staves and some noteheads."""
    import cv2
    import numpy as np

    img = np.full((3508, 2480, 3), 255, dtype=np.uint8)
    color = (gray_value, gray_value, gray_value)
    for top in (500, 1100, 1700, 2300):
        for i in range(5):
            y = top + i * 25
            cv2.line(img, (200, y), (2280, y), color, thickness=3)
        for x in range(300, 2200, 150):
            cv2.ellipse(img, (x, top + 50), (16, 12), -20, 0, 360, (40, 40, 40), -1)
    return img


def _rotate(img, angle: float):
    import cv2

    h, w = img.shape[:2]
    rot = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, rot, (w, h), borderValue=(255, 255, 255))


def test_skew_detected_on_degraded_scan(degraded_scan_page):
    """Regression: faint, noisy, tilted scans previously returned 0.0."""
    from app.services.preprocessor import detect_staff_skew_angle

    assert abs(detect_staff_skew_angle(degraded_scan_page) - 4.6) < 0.3


def test_skew_detected_on_full_resolution_page():
    """A 3° tilt on a clean full-size 300 dpi page is detected and fully corrected."""
    from app.services.preprocessor import deskew_image, detect_staff_skew_angle

    skewed = _rotate(_draw_faint_a4_score_page(), 3.0)
    angle = detect_staff_skew_angle(skewed)
    assert abs(angle + 3.0) < 0.3

    # Re-detecting on the corrected page should give ~0°
    corrected = deskew_image(skewed, angle)
    assert abs(detect_staff_skew_angle(corrected)) < 0.3


def test_skew_zero_on_text_only_page():
    """Text-only pages must not be spuriously rotated."""
    import cv2
    import numpy as np
    from app.services.preprocessor import detect_staff_skew_angle

    img = np.full((1200, 900, 3), 255, dtype=np.uint8)
    cv2.putText(img, "SONG TITLE", (200, 300), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 0), 5)
    cv2.putText(img, "Words and Music by Composer", (120, 500), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    assert abs(detect_staff_skew_angle(img)) < 0.5


def test_skew_zero_on_blank_page():
    import numpy as np
    from app.services.preprocessor import detect_staff_skew_angle

    assert detect_staff_skew_angle(np.full((1000, 800, 3), 255, dtype=np.uint8)) == 0.0


def test_enhance_contrast_darkens_faint_lines_and_keeps_clean_pages():
    import numpy as np
    from app.services.preprocessor import enhance_contrast

    faint = np.full((400, 400), 235, dtype=np.uint8)
    faint[100:103, 20:380] = 170
    enhanced = enhance_contrast(faint)
    assert int(enhanced[101, 200]) < 100
    assert int(enhanced[300, 200]) >= 250

    clean = np.full((400, 400), 255, dtype=np.uint8)
    clean[100:103, 20:380] = 0
    assert np.array_equal(enhance_contrast(clean), clean)


def test_classify_skewed_low_contrast_scan_after_preprocess(degraded_scan_page):
    """Regression: skewed, faint scan is a music page once preprocessed."""
    from app.services.preprocessor import PageType, classify_score_page, preprocess_page

    raw_type, raw_telemetry = classify_score_page(degraded_scan_page)
    assert raw_type != PageType.MUSIC_SCORE  # documents the original failure
    assert raw_telemetry["line_candidates"] == 0

    processed, telemetry = preprocess_page(degraded_scan_page)
    assert abs(telemetry["skew_angle"] - 4.6) < 0.3  # undo the -4.6° tilt
    assert telemetry["contrast_enhanced"] is True
    page_type, page_telemetry = classify_score_page(processed)
    assert page_type == PageType.MUSIC_SCORE, page_telemetry
    assert page_telemetry["staff_clusters"] >= 6


def test_skewed_full_resolution_page_classified_as_music_after_preprocess():
    from app.services.preprocessor import PageType, classify_score_page, preprocess_page

    skewed = _rotate(_draw_faint_a4_score_page(), -4.0)
    processed, _ = preprocess_page(skewed)
    page_type, telemetry = classify_score_page(processed)
    assert page_type == PageType.MUSIC_SCORE
    assert telemetry["staff_clusters"] >= 3


@pytest.mark.parametrize("ink_share", [0.5, 0.75, 0.93])
def test_tiny_holes_counted_in_strips_match_the_whole_page(ink_share: float):
    import cv2
    import numpy as np
    from app.services.preprocessor import _count_tiny_holes

    # Random dots make holes of every size, many of them across the seams between strips
    rng = np.random.default_rng(7)
    ink = (rng.random((700, 300)) < ink_share).astype(np.uint8) * 255
    # A hole of exactly 14 pixels in a column, and one of 15, both across a seam
    ink[50:90, 100:110] = 255
    ink[57:71, 102] = 0
    ink[57:72, 107] = 0

    _, _, stats, _ = cv2.connectedComponentsWithStats(255 - ink, connectivity=4)
    whole_page = int(np.sum(stats[1:, cv2.CC_STAT_AREA] <= 14))

    assert whole_page > 0
    for strip_rows in (16, 64, 512, 1000):
        assert _count_tiny_holes(255 - ink, strip_rows=strip_rows) == whole_page


def test_page_analysis_in_strips_matches_the_whole_page():
    import cv2
    import numpy as np
    from app.services.preprocessor import STRIP_ROWS, _binarize_ink, _small_components

    # Gray paper with uneven light, and staff lines that slope across the seam between two strips
    rows, columns = 2 * STRIP_ROWS + 77, 900
    paper = np.tile(np.linspace(235, 150, columns), (rows, 1))
    page = np.random.default_rng(3).normal(paper, 6).clip(0, 255).astype(np.uint8)
    for y in range(STRIP_ROWS - 60, STRIP_ROWS + 60, 12):
        cv2.line(page, (20, y), (880, y + 9), 60, 2)

    _, otsu = cv2.threshold(page, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    local = cv2.adaptiveThreshold(page, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    ink = _binarize_ink(page)
    assert np.array_equal(ink, cv2.bitwise_or(otsu, local))

    whole_page = cv2.connectedComponentsWithStats(ink, connectivity=8)[2][1:]
    whole_page = whole_page[whole_page[:, cv2.CC_STAT_HEIGHT] <= 25]
    in_strips = _small_components(ink, max_height=25, connectivity=8)
    assert len(whole_page) > 5
    assert sorted(map(tuple, in_strips)) == sorted(map(tuple, whole_page))


def test_pages_are_saved_as_gray_only_when_they_have_no_color(tmp_path):
    import cv2
    import numpy as np
    from app.services.preprocessor import preprocess_image_for_omr, preprocess_page

    page = np.full((1400, 900, 3), 255, np.uint8)
    for y in range(200, 1200, 20):
        cv2.line(page, (60, y), (840, y), (0, 0, 0), 2)
    color_page = page.copy()
    # A single colored mark in the last rows
    cv2.rectangle(color_page, (400, 1290), (460, 1300), (170, 60, 20), -1)

    for name, picture, channels in (("gray", page, 2), ("color", color_page, 3)):
        path = tmp_path / f"{name}.png"
        cv2.imwrite(str(path), picture)
        preprocess_image_for_omr(path)
        assert cv2.imread(str(path), cv2.IMREAD_UNCHANGED).ndim == channels
        assert np.array_equal(cv2.imread(str(path)), preprocess_page(picture)[0])
