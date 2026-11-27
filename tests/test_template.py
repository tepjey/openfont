import re

import cv2
import numpy as np

from openfont.charset import CHARS
from openfont.template import PAGE_PX, box_rects, make_template_pdf, marker_centers, render_page


def test_boxes_cover_charset_and_fit_page():
    rects = box_rects()
    assert [c for c, _ in rects] == CHARS
    for _, (x, y, w, h) in rects:
        assert 0 < x and x + w < PAGE_PX[0] and 0 < y and y + h < PAGE_PX[1]


def test_boxes_do_not_overlap_markers():
    centers = marker_centers(0).values()
    for _, (x, y, w, h) in box_rects():
        for cx, cy in centers:
            assert not (x - 90 < cx < x + w + 90 and y - 90 < cy < y + h + 90)


def test_markers_detectable_on_rendered_page():
    img = np.array(render_page(1).convert("L"))
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50))
    _, ids, _ = det.detectMarkers(img)
    assert sorted(ids.flatten().tolist()) == [4, 5, 14, 15]  # TL, TR + bottom pair moved up


def test_pdf_has_three_pages(tmp_path):
    make_template_pdf(str(tmp_path / "t.pdf"))
    assert len(re.findall(rb"/Type\s*/Page[^s]", (tmp_path / "t.pdf").read_bytes())) == 3


def test_markers_clear_of_printer_bottom_margin():
    # many printers drop the bottom ~18 mm; keep every drawn marker above 30 mm from the bottom edge
    from openfont.template import MARKER, MM
    for cx, cy in marker_centers(0).values():
        assert cy + MARKER / 2 < PAGE_PX[1] - 30 * MM
