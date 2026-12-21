import io
import math
import base64
import cv2
import numpy as np
import fitz  # PyMuPDF
from PIL import Image, ImageOps
from ocr_engine import inpaint_text_regions
from font_manager import (
    list_available_fonts as _fm_list_fonts,
    resolve_font_file as _fm_resolve_font,
    match_cloud_family,
)


def int_to_hex(color_int: int) -> str:
    return f"#{(color_int >> 16) & 255:02x}{(color_int >> 8) & 255:02x}{color_int & 255:02x}"


def hex_to_rgb_float(hex_color: str) -> tuple:
    h = (hex_color or "#000000").lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) if len(h) == 6 else (0.0, 0.0, 0.0)


def list_available_fonts() -> dict:
    return _fm_list_fonts()


def resolve_font_file(requested_font: str, original_font: str, is_bold: bool, is_italic: bool):
    return _fm_resolve_font(requested_font, original_font, is_bold, is_italic)


def convert_image_to_pdf(image_bytes: bytes) -> bytes:
    """Wraps any uploaded picture (JPG/PNG/WEBP/BMP/TIFF) into a 1-page PDF with EXIF fix."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes)))
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        im = bg
    elif im.mode != "RGB":
        im = im.convert("RGB")

    iw, ih = im.size
    scale = 842.0 / float(max(iw, ih))
    pw, ph = iw * scale, ih * scale
    if min(pw, ph) < 260.0 and max(pw, ph) < 1800.0:
        bump = 260.0 / float(min(pw, ph))
        pw, ph = pw * bump, ph * bump

    buf = io.BytesIO()
    im.save(buf, format="PNG")
    doc = fitz.open()
    page = doc.new_page(width=round(pw, 2), height=round(ph, 2))
    page.insert_image(page.rect, stream=buf.getvalue(), keep_proportion=False)
    pdf_bytes = doc.tobytes(deflate=True)
    doc.close()
    return pdf_bytes


def _builtin_base14_name(original_font: str, is_bold: bool, is_italic: bool) -> str:
    t = (original_font or "").lower()
    if any(k in t for k in ("courier", "consola", "mono", "cousine")):
        return "cobi" if (is_bold and is_italic) else ("cobo" if is_bold else ("coit" if is_italic else "cour"))
    if any(k in t for k in ("times", "georgia", "cambria", "serif", "tinos", "caladea", "gelasio")):
        return "tibi" if (is_bold and is_italic) else ("tibo" if is_bold else ("tiit" if is_italic else "tiro"))
    return "hebi" if (is_bold and is_italic) else ("hebo" if is_bold else ("heit" if is_italic else "helv"))


def compute_autofit_size(text: str, font_file, fallback_base14: str, base_size: float, orig_size: float, max_width: float) -> float:
    if not text or not max_width or max_width < 4.0:
        return base_size
    try:
        font_obj = fitz.Font(fontfile=font_file) if font_file else fitz.Font(fallback_base14)
        w = font_obj.text_length(text, fontsize=base_size)
        if w <= max_width + 0.3:
            return base_size
        min_fs = max(5.5, round(float(orig_size or base_size) * 0.55, 1))
        return float(max(min_fs, math.floor(base_size * (max_width / w) * 10.0) / 10.0))
    except Exception:
        return base_size


def sample_bg_from_image(img: Image.Image, bbox: list, scale: float) -> str:
    try:
        w, h = img.size
        x0, y0, x1, y1 = [v * scale for v in bbox]
        pad, pts = max(2, int(2 * scale)), []
        for frac in (0.1, 0.35, 0.65, 0.9):
            sx = int(max(0, min(w - 1, x0 + (x1 - x0) * frac)))
            pts.append((sx, int(max(0, min(h - 1, y0 - pad)))))
            pts.append((sx, int(max(0, min(h - 1, y1 + pad)))))
        mid_y = int(max(0, min(h - 1, (y0 + y1) / 2)))
        pts.extend([(int(max(0, min(w - 1, x0 - pad))), mid_y), (int(max(0, min(w - 1, x1 + pad))), mid_y)])
        colors = sorted([img.getpixel(p) for p in pts], key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
        r, g, b = colors[(len(colors) * 3) // 4]
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return "#ffffff"


def sample_background_color(page: fitz.Page, bbox: list) -> tuple:
    try:
        x0, y0, x1, y1 = bbox
        clip = fitz.Rect(max(0.0, x0 - 3.0), max(0.0, y0 - 3.0), min(page.rect.width, x1 + 3.0), min(page.rect.height, y1 + 3.0))
        pix = page.get_pixmap(clip=clip, dpi=144, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        w, h = img.size
        pts = [(int(w * f), 0) for f in (0.15, 0.5, 0.85)] + [(int(w * f), h - 1) for f in (0.15, 0.5, 0.85)] + [(0, h // 2), (w - 1, h // 2)]
        colors = sorted([img.getpixel(p) for p in pts], key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
        r, g, b = colors[(len(colors) * 3) // 4]
        return (r / 255.0, g / 255.0, b / 255.0)
    except Exception:
        return (1.0, 1.0, 1.0)


def detect_scan_status(page: fitz.Page) -> tuple:
    vis, inv = 0, 0
    try:
        for tr in page.get_texttrace():
            n = sum(1 for ch in tr.get("chars", []) if chr(ch[0]).strip())
            if tr.get("type") == 3:
                inv += n
            else:
                vis += n
    except Exception:
        vis = len(page.get_text("text").strip())
    area = max(1.0, page.rect.width * page.rect.height)
    max_r = 0.0
    try:
        for info in page.get_image_info():
            r = fitz.Rect(info["bbox"]) & page.rect
            if not r.is_empty:
                max_r = max(max_r, (r.width * r.height) / area)
    except Exception:
        pass
    return (vis == 0) or (vis < 20 and max_r > 0.35), inv >= 10


def render_page_to_bgr(pdf_bytes: bytes, page_num: int, dpi: int = 200) -> tuple:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[page_num]
    rect = page.rect
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    code = cv2.COLOR_RGBA2BGR if pix.n == 4 else (cv2.COLOR_GRAY2BGR if pix.n == 1 else cv2.COLOR_RGB2BGR)
    bgr = cv2.cvtColor(arr, code)
    doc.close()
    return bgr.copy(), float(rect.width), float(rect.height)


def parse_pdf(pdf_bytes: bytes, is_image_upload: bool = False) -> dict:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages_data, render_scale = [], 2.0
    for page_num in range(len(doc)):
        page = doc[page_num]
        rect = page.rect
        pix = page.get_pixmap(matrix=fitz.Matrix(render_scale, render_scale), alpha=False)
        img_pil = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img_b64 = base64.b64encode(pix.tobytes("png")).decode("utf-8")
        is_scanned, has_old_ocr = detect_scan_status(page)
        spans = []
        if not is_scanned:
            sid = 0
            for block in page.get_text("dict").get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for sp in line.get("spans", []):
                        txt = sp.get("text", "")
                        if not txt.strip():
                            continue
                        flags, bbox, ofont = sp.get("flags", 0), [round(v, 2) for v in sp["bbox"]], sp.get("font", "Helvetica")
                        spans.append({
                            "id": f"p{page_num}_s{sid}", "text": txt, "bbox": bbox,
                            "origin": [round(v, 2) for v in sp["origin"]], "angle": 0.0,
                            "font": ofont, "matched_cloud_font": match_cloud_family(ofont),
                            "size": round(sp.get("size", 11.0), 2), "color": int_to_hex(sp.get("color", 0)),
                            "bg_color": sample_bg_from_image(img_pil, bbox, render_scale),
                            "bold": bool(flags & 16) or ("bold" in ofont.lower()),
                            "italic": bool(flags & 2) or ("italic" in ofont.lower()), "is_ocr": False,
                        })
                        sid += 1
        pages_data.append({
            "page_num": page_num, "width": round(rect.width, 2), "height": round(rect.height, 2),
            "image": f"data:image/png;base64,{img_b64}", "is_scanned": is_scanned,
            "is_image_upload": is_image_upload, "has_old_ocr": has_old_ocr, "is_ocr_ready": False,
            "skew_angle": 0.0, "flattened": False, "shadows_fixed": False, "spans": spans,
        })
    doc.close()
    return {"page_count": len(pages_data), "pages": pages_data}


def _build_morph_clockwise(pivot_xy, rotation_deg: float):
    """Matches CSS clockwise rotate(+deg) using PyMuPDF morph (negated because Matrix(+a) is CCW)."""
    rot = float(rotation_deg or 0.0) % 360.0
    if rot <= 0.05 or rot >= 359.95:
        return None
    return (fitz.Point(float(pivot_xy[0]), float(pivot_xy[1])), fitz.Matrix(-rot))


def _edit_pivot_fallback(e: dict):
    if e.get("pivot") and len(e["pivot"]) == 2:
        return e["pivot"]
    if e.get("bbox"):
        dx, dy = float(e.get("dx", 0.0)), float(e.get("dy", 0.0))
        return [(float(e["bbox"][0]) + float(e["bbox"][2])) / 2.0 + dx, (float(e["bbox"][1]) + float(e["bbox"][3])) / 2.0 + dy]
    return None


def _insert_visible_text(
    page: fitz.Page, point: fitz.Point, text: str, size: float, color_hex: str,
    font_choice: str, orig_font: str, bold: bool, italic: bool, fontname: str,
    auto_fit: bool = False, orig_size: float = None, max_width: float = None,
    rotation: float = 0.0, pivot: list = None,
):
    if not text:
        return
    color = hex_to_rgb_float(color_hex)
    font_file = resolve_font_file(font_choice, orig_font, bold, italic)
    fallback = _builtin_base14_name(orig_font, bold, italic)
    final_size = float(size)
    if auto_fit and max_width:
        final_size = compute_autofit_size(text, font_file, fallback, final_size, float(orig_size or size), float(max_width))
    morph = _build_morph_clockwise(pivot if (pivot and len(pivot) == 2) else [point.x, point.y], rotation)
    if font_file:
        try:
            page.insert_text(point, text, fontsize=final_size, fontname=fontname, fontfile=font_file, color=color, morph=morph, overlay=True)
            return
        except Exception:
            pass
    page.insert_text(point, text, fontsize=final_size, fontname=fallback, color=color, morph=morph, overlay=True)


def _draw_whiteouts(page: fitz.Page, page_whiteouts: list):
    for w_item in page_whiteouts:
        x, y = float(w_item.get("x", 0)), float(w_item.get("y", 0))
        w, h = max(2.0, float(w_item.get("w", 10))), max(2.0, float(w_item.get("h", 10)))
        fill = hex_to_rgb_float(w_item.get("color", "#ffffff"))
        morph = _build_morph_clockwise([x + w / 2.0, y + h / 2.0], float(w_item.get("rotation", 0.0) or 0.0))
        page.draw_rect(fitz.Rect(x, y, x + w, y + h), color=fill, fill=fill, width=0, morph=morph, overlay=True)


def _insert_images(page: fitz.Page, page_images: list):
    for img_item in page_images:
        data_url = img_item.get("data_url", "")
        if not data_url or "," not in data_url:
            continue
        try:
            raw = base64.b64decode(data_url.split(",", 1)[1])
        except Exception:
            continue
        x, y = float(img_item.get("x", 0)), float(img_item.get("y", 0))
        w, h = max(4.0, float(img_item.get("w", 50))), max(4.0, float(img_item.get("h", 30)))
        rot = float(img_item.get("rotation", 0.0) or 0.0) % 360.0

        if 0.05 < rot < 359.95:
            try:
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                # Match stretched aspect ratio if user resized freely with Shift
                if abs((im.width / max(im.height, 1)) - (w / h)) > 0.02:
                    target_w = max(8, min(1400, int(round(max(im.width, im.height) * (w / max(w, h))))))
                    target_h = max(8, min(1400, int(round(target_w * (h / w)))))
                    im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
                px_x, px_y = im.width / w, im.height / h
                im_rot = im.rotate(-rot, expand=True, resample=Image.Resampling.BICUBIC)
                ew, eh = im_rot.width / px_x, im_rot.height / px_y
                cx, cy = x + w / 2.0, y + h / 2.0
                out_buf = io.BytesIO()
                im_rot.save(out_buf, format="PNG")
                page.insert_image(fitz.Rect(cx - ew / 2.0, cy - eh / 2.0, cx + ew / 2.0, cy + eh / 2.0), stream=out_buf.getvalue(), keep_proportion=False, overlay=True)
                continue
            except Exception:
                pass
        page.insert_image(fitz.Rect(x, y, x + w, y + h), stream=raw, keep_proportion=False, overlay=True)


def _rebuild_ocr_page(out_doc, width, height, ocr_info, page_edits, page_new, page_wo, page_img, page_num):
    new_page = out_doc.new_page(width=width, height=height)
    edited_ids = {e.get("id") for e in page_edits if e.get("id")}
    regions = [{"bbox": sp["ocr_bbox_px"], "poly": sp.get("ocr_poly_px")} for sp in ocr_info["spans"] if sp["id"] in edited_ids and sp.get("ocr_bbox_px")]
    clean_bgr = inpaint_text_regions(ocr_info["img_bgr"], regions) if regions else ocr_info["img_bgr"]
    ok, buf = cv2.imencode(".png", clean_bgr)
    if not ok:
        raise RuntimeError(f"Failed to encode cleaned scan for page {page_num + 1}.")
    new_page.insert_image(new_page.rect, stream=buf.tobytes(), keep_proportion=False, overlay=True)

    ocr_ff = resolve_font_file("gfont:Arimo", "arimo", False, False)
    if ocr_ff:
        ocr_fn, ocr_fo = "FOCR", fitz.Font(fontfile=ocr_ff)
        new_page.insert_font(fontname=ocr_fn, fontfile=ocr_ff)
    else:
        ocr_fn, ocr_fo = "helv", fitz.Font("helv")

    for sp in ocr_info["spans"]:
        if sp["id"] in edited_ids or not sp.get("text"):
            continue
        x0, y0, x1, y1 = sp["bbox"]
        bw, bh = max(4.0, x1 - x0), max(4.0, y1 - y0)
        tl = ocr_fo.text_length(sp["text"], fontsize=1)
        fs = min(max(bw / tl, 4.0), bh * 1.35) if tl > 0 else bh * 0.8
        base_y = y1 + (ocr_fo.descender * fs if any(ch in "gjpqy,;()[]" for ch in sp["text"]) else 0.0)
        center = sp.get("center") or [(x0 + x1) / 2.0, (y0 + y1) / 2.0]
        try:
            new_page.insert_text(fitz.Point(x0, base_y), sp["text"], fontsize=fs, fontname=ocr_fn, render_mode=3, morph=_build_morph_clockwise(center, float(sp.get("angle", 0.0) or 0.0)), overlay=True)
        except Exception:
            pass

    _draw_whiteouts(new_page, page_wo)
    for i, e in enumerate(page_edits):
        if not e.get("new_text"):
            continue
        ox, oy = e.get("target_origin") or e["origin"]
        orig_w = max(4.0, float(e["bbox"][2]) - float(e["bbox"][0])) if e.get("bbox") else None
        _insert_visible_text(
            new_page, fitz.Point(float(ox), float(oy)), e["new_text"], float(e.get("size", 11.0)),
            e.get("color", "#000000"), e.get("font_choice", "auto"), e.get("orig_font", "arimo"),
            bool(e.get("bold", False)), bool(e.get("italic", False)), f"O{page_num}_{i}",
            auto_fit=bool(e.get("auto_fit", False)), orig_size=float(e.get("orig_size", e.get("size", 11.0))),
            max_width=orig_w, rotation=float(e.get("rotation", 0.0) or 0.0), pivot=_edit_pivot_fallback(e),
        )
    for i, item in enumerate(page_new):
        _insert_visible_text(
            new_page, fitz.Point(float(item["x"]), float(item["y"])), item.get("text", ""),
            float(item.get("size", 12.0)), item.get("color", "#000000"), item.get("font_choice", "gfont:Arimo"),
            "arimo", bool(item.get("bold", False)), bool(item.get("italic", False)), f"ON{page_num}_{i}",
            rotation=float(item.get("rotation", 0.0) or 0.0), pivot=item.get("pivot"),
        )
    _insert_images(new_page, page_img)


def apply_edits_to_pdf(pdf_bytes: bytes, edits: list, new_texts: list, ocr_pages: dict = None, whiteouts: list = None, images: list = None) -> bytes:
    ocr_pages, whiteouts, images = ocr_pages or {}, whiteouts or [], images or []
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    edits_by_page, new_by_page, wo_by_page, img_by_page = {}, {}, {}, {}
    for e in edits: edits_by_page.setdefault(int(e["page_num"]), []).append(e)
    for t in new_texts: new_by_page.setdefault(int(t["page_num"]), []).append(t)
    for w in whiteouts: wo_by_page.setdefault(int(w["page_num"]), []).append(w)
    for im in images: img_by_page.setdefault(int(im["page_num"]), []).append(im)

    for page_num in range(total_pages):
        if page_num in ocr_pages:
            continue
        pe, pn, pw, pi = edits_by_page.get(page_num, []), new_by_page.get(page_num, []), wo_by_page.get(page_num, []), img_by_page.get(page_num, [])
        if not (pe or pn or pw or pi):
            continue
        page = doc[page_num]
        if pe:
            for e in pe:
                x0, y0, x1, y1 = e["bbox"]
                rect = fitz.Rect(x0, y0 + 0.4, x1, y1 - 0.4) if (y1 - y0) > 1.5 else fitz.Rect(x0, y0, x1, y1)
                page.add_redact_annot(rect, fill=sample_background_color(page, e["bbox"]))
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

        _draw_whiteouts(page, pw)
        for i, e in enumerate(pe):
            if not e.get("new_text"):
                continue
            ox, oy = e.get("target_origin") or e["origin"]
            orig_w = max(4.0, float(e["bbox"][2]) - float(e["bbox"][0])) if e.get("bbox") else None
            _insert_visible_text(
                page, fitz.Point(float(ox), float(oy)), e["new_text"], float(e.get("size", 11.0)),
                e.get("color", "#000000"), e.get("font_choice", "auto"), e.get("orig_font", "arimo"),
                bool(e.get("bold", False)), bool(e.get("italic", False)), f"F{page_num}_{i}",
                auto_fit=bool(e.get("auto_fit", False)), orig_size=float(e.get("orig_size", e.get("size", 11.0))),
                max_width=orig_w, rotation=float(e.get("rotation", 0.0) or 0.0), pivot=_edit_pivot_fallback(e),
            )
        for i, item in enumerate(pn):
            _insert_visible_text(
                page, fitz.Point(float(item["x"]), float(item["y"])), item.get("text", ""),
                float(item.get("size", 12.0)), item.get("color", "#000000"), item.get("font_choice", "gfont:Arimo"),
                "arimo", bool(item.get("bold", False)), bool(item.get("italic", False)), f"N{page_num}_{i}",
                rotation=float(item.get("rotation", 0.0) or 0.0), pivot=item.get("pivot"),
            )
        _insert_images(page, pi)

    if not ocr_pages:
        out_bytes = doc.tobytes(garbage=4, deflate=True)
        doc.close()
        return out_bytes

    out_doc = fitz.open()
    for page_num in range(total_pages):
        if page_num in ocr_pages:
            r = doc[page_num].rect
            _rebuild_ocr_page(out_doc, r.width, r.height, ocr_pages[page_num], edits_by_page.get(page_num, []), new_by_page.get(page_num, []), wo_by_page.get(page_num, []), img_by_page.get(page_num, []), page_num)
        else:
            out_doc.insert_pdf(doc, from_page=page_num, to_page=page_num)

    out_bytes = out_doc.tobytes(garbage=4, deflate=True)
    out_doc.close()
    doc.close()
    return out_bytes