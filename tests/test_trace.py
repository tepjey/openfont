import cv2
import numpy as np
import pytest

from openfont.trace import trace


def signed_area(c):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(c, c[1:] + c[:1]))


def ring_mask():
    m = np.zeros((200, 200), np.uint8)
    cv2.circle(m, (100, 100), 60, 255, -1)
    cv2.circle(m, (100, 100), 30, 0, -1)
    return m


def test_ring_has_outer_and_hole_with_opposite_winding():
    cs = trace(ring_mask())
    assert len(cs) == 2
    areas = sorted(signed_area(c) for c in cs)
    assert areas[0] < 0 < areas[1] and abs(areas[0]) > abs(areas[1])


def test_baseline_mapping():
    m = np.zeros((200, 100), np.uint8)
    m[100:140, 20:80] = 255  # bottom edge at 0.70 * 200 = baseline
    ys = [y for c in trace(m) for _, y in c]
    assert min(ys) == pytest.approx(0, abs=25) and max(ys) == pytest.approx(357, abs=25)  # 0.2 box = 0.2 * K


def test_specks_dropped_and_empty_ok():
    m = np.zeros((200, 100), np.uint8)
    m[50, 50] = 255
    assert trace(m) == []


def test_island_inside_hole_is_outer():
    m = ring_mask()
    cv2.circle(m, (100, 100), 10, 255, -1)
    areas = [signed_area(c) for c in trace(m)]
    assert sum(a < 0 for a in areas) == 2 and sum(a > 0 for a in areas) == 1


def test_xheight_guide_maps_to_500_units():
    from openfont.template import XHEIGHT
    m = np.zeros((200, 100), np.uint8)
    m[round(XHEIGHT * 200):140, 20:80] = 255  # ink from x-height guide to baseline
    ys = [y for c in trace(m) for _, y in c]
    assert max(ys) == pytest.approx(500, abs=25) and min(ys) == pytest.approx(0, abs=25)


def test_small_dot_survives_tracing():
    m = np.zeros((200, 240), np.uint8)
    cv2.circle(m, (120, 80), 3, 255, -1)  # ~29 px dot, like a ballpoint i-dot
    m[95:125, 117:123] = 255
    assert len(trace(m)) == 2


def test_custom_baseline_and_xheight():
    m = np.zeros((200, 100), np.uint8)
    m[90:120, 20:80] = 255  # writer's x-height 30 px, sitting at row 120
    ys = [y for c in trace(m, baseline=120, xheight=30) for _, y in c]
    assert min(ys) == pytest.approx(0, abs=30) and max(ys) == pytest.approx(500, abs=30)
