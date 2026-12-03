"""DigitReader on synthetic text drawn with OpenCV's font (no game assets needed)."""
import cv2
import numpy as np
import pytest

from clashbot.ocr import DigitReader

FONT = cv2.FONT_HERSHEY_SIMPLEX
SCALE, THICK = 1.2, 2


def render(text: str) -> np.ndarray:
    img = np.zeros((60, 40 + 30 * len(text)), np.uint8)
    cv2.putText(img, text, (10, 45), FONT, SCALE, 255, THICK, cv2.LINE_AA)
    return img


def crop_glyph(ch: str) -> np.ndarray:
    img = render(ch)
    ys, xs = np.nonzero(img)
    # 1px margin so the template includes some background
    return img[ys.min() - 1 : ys.max() + 2, xs.min() - 1 : xs.max() + 2]


@pytest.fixture
def reader(tmp_path):
    for d in "0123456789":
        cv2.imwrite(str(tmp_path / f"{d}.png"), crop_glyph(d))
    cv2.imwrite(str(tmp_path / "slash.png"), crop_glyph("/"))
    return DigitReader(tmp_path, threshold=0.9)


def screen_with(text: str) -> tuple[np.ndarray, list[int]]:
    img = cv2.cvtColor(render(text), cv2.COLOR_GRAY2BGR)
    return img, [0, 0, img.shape[1], img.shape[0]]


@pytest.mark.parametrize("text", ["0", "7", "1234", "905381", "100000"])
def test_reads_numbers(reader, text):
    s, region = screen_with(text)
    assert reader.read(s, region) == int(text)


def test_reads_builder_fraction(reader):
    s, region = screen_with("2/5")
    assert reader.read_fraction(s, region) == (2, 5)


def test_empty_region_reads_nothing(reader):
    s = np.zeros((60, 200, 3), np.uint8)
    assert reader.read(s, [0, 0, 200, 60]) is None
    assert reader.read_fraction(s, [0, 0, 200, 60]) is None
