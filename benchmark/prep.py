"""Image preprocessing variants for receipt OCR, to be measured not assumed.

Each function takes a BGR image and returns an image ready for Tesseract.
"""
import cv2
import numpy as np


def _gray(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def none(img):
    return img


def gray(img):
    return _gray(img)


def upscale2(img):
    """Tesseract likes roughly 300 DPI; SROIE scans are small."""
    g = _gray(img)
    return cv2.resize(g, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)


def otsu(img):
    g = _gray(img)
    _, out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


def adaptive(img):
    g = _gray(img)
    return cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                 cv2.THRESH_BINARY, 31, 11)


def upscale_otsu(img):
    g = upscale2(img)
    _, out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


def denoise_otsu(img):
    g = _gray(img)
    g = cv2.bilateralFilter(g, 7, 50, 50)
    _, out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


def _deskew_angle(binary):
    """Estimate skew from the minimum-area rect of the dark pixels."""
    coords = np.column_stack(np.where(binary < 128))
    if coords.shape[0] < 50:
        return 0.0
    angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
    if angle < -45:
        angle += 90
    elif angle > 45:
        angle -= 90
    # Receipt photos are rarely rotated more than a few degrees; a large
    # estimate almost always means the estimator was fooled.
    return angle if abs(angle) <= 15 else 0.0


def deskew_otsu(img):
    g = _gray(img)
    _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    angle = _deskew_angle(b)
    if abs(angle) < 0.3:
        return b
    h, w = b.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(b, m, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def upscale_denoise_otsu(img):
    g = upscale2(img)
    g = cv2.bilateralFilter(g, 7, 50, 50)
    _, out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


VARIANTS = {
    "none": none,
    "gray": gray,
    "upscale2": upscale2,
    "otsu": otsu,
    "adaptive": adaptive,
    "upscale_otsu": upscale_otsu,
    "denoise_otsu": denoise_otsu,
    "deskew_otsu": deskew_otsu,
    "upscale_denoise_otsu": upscale_denoise_otsu,
}
