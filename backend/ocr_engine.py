import os
import base64
import time
import urllib.request
import cv2
import numpy as np

BASE_DIR = os.path.dirname(__file__)
MODELS_DIR = os.path.join(BASE_DIR, "models")
os.makedirs(MODELS_DIR, exist_ok=True)

UVDOC_REPO_BASE = "https://huggingface.co/fredcallagan/uvdoc-grid-onnx/resolve/main"
UVDOC_ONNX_NAME = "UVDoc_grid.onnx"
UVDOC_DATA_NAME = "UVDoc_grid.onnx.data"
UVDOC_ONNX_PATH = os.path.join(MODELS_DIR, UVDOC_ONNX_NAME)
UVDOC_DATA_PATH = os.path.join(MODELS_DIR, UVDOC_DATA_NAME)

_OCR_ENGINE = None
_UVDOC_SESSION = None
_UVDOC_INPUT_NAME = None
_UVDOC_LAST_FAIL = 0.0
_UVDOC_RETRY_SECONDS = 120.0


def get_ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError("RapidOCR is not installed. Run: pip install rapidocr-onnxruntime") from exc
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def _download_file_atomic(url: str, dest_path: str, min_bytes: int):
    tmp_path = dest_path + ".tmp"
    req = urllib.request.Request(url, headers={"User-Agent": "SnapPDF-Dewarp/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        with open(tmp_path, "wb") as out_f:
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                out_f.write(chunk)
    if not os.path.exists(tmp_path) or os.path.getsize(tmp_path) < min_bytes:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise RuntimeError(f"Incomplete download: {os.path.basename(dest_path)}")
    os.replace(tmp_path, dest_path)


def ensure_uvdoc_model() -> bool:
    """Downloads UVDoc_grid.onnx + sidecar data once (~32 MB total)."""
    global _UVDOC_LAST_FAIL
    has_onnx = os.path.exists(UVDOC_ONNX_PATH) and os.path.getsize(UVDOC_ONNX_PATH) > 100_000
    has_data = os.path.exists(UVDOC_DATA_PATH) and os.path.getsize(UVDOC_DATA_PATH) > 10_000_000
    if has_onnx and has_data:
        return True
    if (time.time() - _UVDOC_LAST_FAIL) < _UVDOC_RETRY_SECONDS:
        return False
    try:
        if not has_onnx:
            _download_file_atomic(f"{UVDOC_REPO_BASE}/{UVDOC_ONNX_NAME}", UVDOC_ONNX_PATH, 100_000)
        if not has_data:
            _download_file_atomic(f"{UVDOC_REPO_BASE}/{UVDOC_DATA_NAME}", UVDOC_DATA_PATH, 10_000_000)
        return True
    except Exception:
        _UVDOC_LAST_FAIL = time.time()
        return False


def get_uvdoc_session():
    global _UVDOC_SESSION, _UVDOC_INPUT_NAME
    if _UVDOC_SESSION is not None:
        return _UVDOC_SESSION, _UVDOC_INPUT_NAME
    if not ensure_uvdoc_model():
        return None, None
    try:
        import onnxruntime as ort
        session = ort.InferenceSession(UVDOC_ONNX_PATH, providers=["CPUExecutionProvider"])
        _UVDOC_SESSION = session
        _UVDOC_INPUT_NAME = session.get_inputs()[0].name
        return _UVDOC_SESSION, _UVDOC_INPUT_NAME
    except Exception:
        return None, None


def dewarp_image(img_bgr: np.ndarray) -> tuple:
    """Flattens curved book pages & camera perspective with UVDoc_grid.onnx + cv2.remap()."""
    session, inp_name = get_uvdoc_session()
    if session is None:
        return img_bgr, False, "Auto-Flatten skipped (UVDoc model unavailable offline)."
    h_orig, w_orig = img_bgr.shape[:2]
    try:
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(img_rgb, (496, 720), interpolation=cv2.INTER_AREA)
        blob = np.transpose(resized.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
        result = session.run(None, {inp_name: blob})[0]  # (1, 2, 45, 31)
        grid = np.transpose(result[0], (1, 2, 0))
        if not np.isfinite(grid).all():
            return img_bgr, False, "Auto-Flatten skipped (unstable warp grid)."
        grid_up = cv2.resize(grid, (w_orig, h_orig), interpolation=cv2.INTER_LINEAR)
        map_x = ((grid_up[..., 0] + 1.0) * 0.5) * float(w_orig - 1)
        map_y = ((grid_up[..., 1] + 1.0) * 0.5) * float(h_orig - 1)
        unwarped = cv2.remap(
            img_bgr, map_x.astype(np.float32), map_y.astype(np.float32),
            interpolation=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
        )
        return unwarped, True, ""
    except Exception as exc:
        return img_bgr, False, f"Auto-Flatten skipped ({exc})."


def cleanup_shadows(img_bgr: np.ndarray, strength: float = 0.82) -> np.ndarray:
    """Softly lifts dark spine/corner shadows in LAB lightness space."""
    h, w = img_bgr.shape[:2]
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    scale = min(1.0, 600.0 / float(max(h, w)))
    l_small = cv2.resize(l_ch, (max(32, int(round(w * scale))), max(32, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
    dilated = cv2.dilate(l_small, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)), iterations=1)
    bg_small = cv2.GaussianBlur(dilated, (0, 0), sigmaX=18, sigmaY=18)
    bg = cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    l_f = l_ch.astype(np.float32)
    gain = np.clip(240.0 / np.maximum(bg, 45.0), 0.9, 3.0)
    l_out = np.clip(l_f * (1.0 - strength) + np.clip(l_f * gain, 0.0, 255.0) * strength, 0.0, 255.0).astype(np.uint8)
    return cv2.cvtColor(cv2.merge([l_out, a_ch, b_ch]), cv2.COLOR_LAB2BGR)


def _median_corner_bgr(img_bgr: np.ndarray) -> tuple:
    h, w = img_bgr.shape[:2]
    py, px = max(4, min(20, h // 25)), max(4, min(20, w // 25))
    patches = [img_bgr[:py, :px], img_bgr[:py, w - px:], img_bgr[h - py:, :px], img_bgr[h - py:, w - px:]]
    med = np.median(np.vstack([p.reshape(-1, 3) for p in patches]), axis=0)
    return (int(med[0]), int(med[1]), int(med[2]))


def deskew_image(img_bgr: np.ndarray) -> tuple:
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(cv2.GaussianBlur(gray, (5, 5), 0), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    my, mx = max(2, int(h * 0.03)), max(2, int(w * 0.03))
    binary[:my, :] = 0; binary[h - my:, :] = 0; binary[:, :mx] = 0; binary[:, w - mx:] = 0
    dilated = cv2.dilate(binary, cv2.getStructuringElement(cv2.MORPH_RECT, (max(15, w // 60), 3)), iterations=2)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    angles = []
    min_area = max(250, (w * h) * 0.00015)
    for cnt in contours:
        if cv2.contourArea(cnt) < min_area:
            continue
        (_, _), (rw, rh), raw_angle = cv2.minAreaRect(cnt)
        if min(rw, rh) < 4:
            continue
        long_s, short_s, ang = (rh, rw, raw_angle - 90.0) if rw < rh else (rw, rh, raw_angle)
        while ang > 45.0: ang -= 90.0
        while ang < -45.0: ang += 90.0
        if long_s / max(short_s, 1.0) >= 2.2:
            angles.append(ang)
    if len(angles) < 3:
        return img_bgr, 0.0
    med = float(np.median(angles))
    if abs(med) < 0.4 or abs(med) > 15.0:
        return img_bgr, 0.0
    mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), med, 1.0)
    rot = cv2.warpAffine(img_bgr, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=_median_corner_bgr(img_bgr))
    return rot, round(med, 2)


def sample_bg_color_rgb(img_rgb: np.ndarray, bbox_px: list) -> tuple:
    h, w = img_rgb.shape[:2]
    x0, y0, x1, y1 = [int(round(v)) for v in bbox_px]
    pad, pts = 4, []
    for frac in (0.1, 0.35, 0.65, 0.9):
        sx = max(0, min(w - 1, int(x0 + (x1 - x0) * frac)))
        pts.append(img_rgb[max(0, min(h - 1, y0 - pad)), sx])
        pts.append(img_rgb[max(0, min(h - 1, y1 + pad)), sx])
    mid_y = max(0, min(h - 1, (y0 + y1) // 2))
    pts.append(img_rgb[mid_y, max(0, min(w - 1, x0 - pad))])
    pts.append(img_rgb[mid_y, max(0, min(w - 1, x1 + pad))])
    arr = np.array(pts, dtype=np.float32)
    order = np.argsort(0.299 * arr[:, 0] + 0.587 * arr[:, 1] + 0.114 * arr[:, 2])
    rgb = arr[order[(len(order) * 3) // 4]]
    return (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def sample_ink_color_hex(img_rgb: np.ndarray, bbox_px: list) -> str:
    h, w = img_rgb.shape[:2]
    crop = img_rgb[max(0, int(bbox_px[1])):min(h, int(bbox_px[3])), max(0, int(bbox_px[0])):min(w, int(bbox_px[2]))]
    if crop.size == 0:
        return "#000000"
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    dark = crop[gray <= np.percentile(gray, 15)]
    if len(dark) == 0:
        return "#000000"
    r, g, b = [int(v) for v in np.median(dark, axis=0)]
    return f"#{r:02x}{g:02x}{b:02x}"


def estimate_bold_flag(img_gray: np.ndarray, bbox_px: list) -> bool:
    h, w = img_gray.shape[:2]
    x0, y0, x1, y1 = max(0, int(bbox_px[0])), max(0, int(bbox_px[1])), min(w, int(bbox_px[2])), min(h, int(bbox_px[3]))
    crop = img_gray[y0:y1, x0:x1]
    if crop.size < 40 or (y1 - y0) < 12:
        return False
    _, ink = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if np.count_nonzero(ink) < 15:
        return False
    dist = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
    return (float(np.percentile(dist[ink > 0], 90)) / float(y1 - y0)) > 0.145


def inpaint_text_regions(img_bgr: np.ndarray, regions: list) -> np.ndarray:
    """Erases ink pixels of edited/moved scanned text using polygon-clipped Telea inpainting."""
    if not regions:
        return img_bgr
    h, w = img_bgr.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    gray_full = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    for reg in regions:
        box, poly = (reg.get("bbox"), reg.get("poly")) if isinstance(reg, dict) else (reg, None)
        if not box:
            continue
        bx0, by0, bx1, by1 = [int(round(v)) for v in box]
        x0, y0, x1, y1 = max(0, bx0 - 1), max(0, by0 - 1), min(w, bx1 + 1), min(h, by1 + 1)
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        rx0, ry0, rx1, ry1 = max(0, x0 - 4), max(0, y0 - 4), min(w, x1 + 4), min(h, y1 + 4)
        ring = gray_full[ry0:ry1, rx0:rx1].copy()
        ring[(y0 - ry0):(y1 - ry0), (x0 - rx0):(x1 - rx0)] = 255
        valid = ring[ring < 255] if np.any(ring < 255) else np.array([245])
        bg_lum = float(np.percentile(valid, 75)) if len(valid) else 245.0

        crop_gray = gray_full[y0:y1, x0:x1]
        local = (crop_gray < (bg_lum - 22.0)).astype(np.uint8) * 255
        if np.count_nonzero(local) < (crop_gray.size * 0.025):
            local = (crop_gray < (bg_lum - 10.0)).astype(np.uint8) * 255

        if poly and len(poly) >= 4:
            pmask = np.zeros_like(local)
            pts = np.array([[int(round(px - x0)), int(round(py - y0))] for px, py in poly], dtype=np.int32)
            cv2.fillPoly(pmask, [pts], 255)
            local = cv2.bitwise_and(local, pmask)

        local[np.mean(local > 0, axis=1) > 0.85, :] = 0
        local[:, np.mean(local > 0, axis=0) > 0.85] = 0
        local = cv2.dilate(local, np.ones((3, 3), dtype=np.uint8), iterations=2 if (y1 - y0) >= 24 else 1)
        mask[y0:y1, x0:x1] = np.maximum(mask[y0:y1, x0:x1], local)

    return cv2.inpaint(img_bgr, mask, inpaintRadius=4, flags=cv2.INPAINT_TELEA) if np.any(mask) else img_bgr


def run_ocr_on_page(
    img_bgr: np.ndarray,
    page_width_pt: float,
    page_height_pt: float,
    page_num: int,
    auto_deskew: bool = True,
    auto_flatten: bool = True,
    fix_shadows: bool = True,
) -> dict:
    notes, flattened, shadows_fixed, skew_angle = [], False, False, 0.0
    if auto_flatten:
        img_bgr, flattened, note = dewarp_image(img_bgr)
        if note:
            notes.append(note)
    if fix_shadows:
        img_bgr = cleanup_shadows(img_bgr, strength=0.82)
        shadows_fixed = True
    if auto_deskew:
        img_bgr, skew_angle = deskew_image(img_bgr)

    img_h, img_w = img_bgr.shape[:2]
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    img_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    result, _ = get_ocr_engine()(img_rgb)
    sx, sy = page_width_pt / float(img_w), page_height_pt / float(img_h)

    raw_spans = []
    if result:
        for item in result:
            if not item or len(item) < 3:
                continue
            box, text, score = item[0], str(item[1]).strip(), float(item[2])
            if not text or score < 0.35:
                continue
            pts = np.array(box, dtype=np.float32)
            if pts.shape[0] < 4:
                continue
            x0_px, y0_px = max(0.0, float(pts[:, 0].min())), max(0.0, float(pts[:, 1].min()))
            x1_px, y1_px = min(float(img_w), float(pts[:, 0].max())), min(float(img_h), float(pts[:, 1].max()))
            if (x1_px - x0_px) < 3 or (y1_px - y0_px) < 3:
                continue

            pts_pt = np.column_stack([pts[:, 0] * sx, pts[:, 1] * sy])
            top_dx, top_dy = float(pts_pt[1, 0] - pts_pt[0, 0]), float(pts_pt[1, 1] - pts_pt[0, 1])
            left_dx, left_dy = float(pts_pt[3, 0] - pts_pt[0, 0]), float(pts_pt[3, 1] - pts_pt[0, 1])
            poly_w_pt, poly_h_pt = max(4.0, float(np.hypot(top_dx, top_dy))), max(4.0, float(np.hypot(left_dx, left_dy)))
            angle_deg = float(np.degrees(np.arctan2(top_dy, top_dx)))
            angle_deg = 0.0 if (abs(angle_deg) < 0.8 or abs(angle_deg) > 45.0) else round(angle_deg, 1)

            cx_pt, cy_pt = float(pts_pt[:, 0].mean()), float(pts_pt[:, 1].mean())
            if angle_deg != 0.0:
                ux0, uy0 = round(cx_pt - poly_w_pt * 0.5, 2), round(cy_pt - poly_h_pt * 0.5, 2)
                ux1, uy1 = round(cx_pt + poly_w_pt * 0.5, 2), round(cy_pt + poly_h_pt * 0.5, 2)
                span_bbox, h_size = [ux0, uy0, ux1, uy1], poly_h_pt
                base_x, base_y = ux0, round(uy1 - poly_h_pt * 0.16, 2)
            else:
                x0_pt, y0_pt, x1_pt, y1_pt = round(x0_px * sx, 2), round(y0_px * sy, 2), round(x1_px * sx, 2), round(y1_px * sy, 2)
                span_bbox, h_size = [x0_pt, y0_pt, x1_pt, y1_pt], y1_pt - y0_pt
                base_x, base_y = x0_pt, round(y1_pt - h_size * 0.16, 2)

            size_pt = round(min(max(h_size * 0.78, 6.0), 72.0) * 2.0) / 2.0
            bbox_px = [int(round(x0_px)), int(round(y0_px)), int(round(x1_px)), int(round(y1_px))]
            bg_r, bg_g, bg_b = sample_bg_color_rgb(img_rgb, bbox_px)

            raw_spans.append({
                "text": text, "bbox": span_bbox, "origin": [base_x, base_y],
                "angle": angle_deg, "center": [round(cx_pt, 2), round(cy_pt, 2)],
                "font": "Arial (OCR)", "size": size_pt, "color": sample_ink_color_hex(img_rgb, bbox_px),
                "bg_color": f"#{bg_r:02x}{bg_g:02x}{bg_b:02x}", "bold": estimate_bold_flag(img_gray, bbox_px),
                "italic": False, "is_ocr": True, "confidence": round(score, 2),
                "ocr_bbox_px": bbox_px, "ocr_poly_px": [[int(round(p[0])), int(round(p[1]))] for p in pts],
            })

    raw_spans.sort(key=lambda s: (round(s["bbox"][1] / 6.0), s["bbox"][0]))
    for idx, sp in enumerate(raw_spans):
        sp["id"] = f"p{page_num}_ocr{idx}"

    ok, buf = cv2.imencode(".png", img_bgr)
    if not ok:
        raise RuntimeError("Failed to encode OCR preview image.")
    return {
        "img_bgr": img_bgr, "img_w": img_w, "img_h": img_h,
        "image_b64": f"data:image/png;base64,{base64.b64encode(buf.tobytes()).decode('utf-8')}",
        "spans": raw_spans, "skew_angle": skew_angle, "flattened": flattened,
        "shadows_fixed": shadows_fixed, "notes": notes,
    }