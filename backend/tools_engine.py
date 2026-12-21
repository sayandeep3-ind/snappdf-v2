import io
import os
import re
import csv
import base64
import zipfile
import tempfile
from datetime import datetime
import fitz  # PyMuPDF
from PIL import Image, ImageOps, ImageDraw, ImageFont
from font_manager import resolve_font_file


def _hex_to_rgb_float(hex_color: str) -> tuple:
    h = (hex_color or "#334155").lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) if len(h) == 6 else (0.2, 0.25, 0.33)


def _hex_to_rgba_int(hex_color: str, opacity: float) -> tuple:
    h = (hex_color or "#dc2626").lstrip("#")
    if len(h) != 6:
        r, g, b = 220, 38, 38
    else:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    a = int(round(max(0.05, min(1.0, float(opacity))) * 255))
    return (r, g, b, a)


# ==============================================================================
# STEP A TOOLS (Preview, Merge, Split, Transform, Compress, Crop, Protect, Unlock, JPG<->PDF)
# ==============================================================================
def render_pdf_preview(pdf_bytes: bytes, max_pages: int = 80, scale: float = 0.45, first_page_only: bool = False) -> dict:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(doc)
    limit = 1 if first_page_only else min(total, max_pages)
    pages = []
    for idx in range(limit):
        page = doc[idx]
        rect = page.rect
        cap = 900.0 if first_page_only else 280.0
        eff = min(scale, cap / max(rect.width, rect.height, 1.0))
        pix = page.get_pixmap(matrix=fitz.Matrix(eff, eff), alpha=False)
        img_bytes = pix.tobytes("jpeg", jpg_quality=80)
        pages.append({
            "page_num": idx,
            "width": round(rect.width, 2),
            "height": round(rect.height, 2),
            "image": f"data:image/jpeg;base64,{base64.b64encode(img_bytes).decode('utf-8')}",
        })
    doc.close()
    return {"page_count": total, "shown_count": len(pages), "pages": pages}


def merge_pdfs(pdf_bytes_list: list) -> bytes:
    if len(pdf_bytes_list) < 2:
        raise ValueError("Please upload at least 2 PDF files to merge.")
    out = fitz.open()
    for raw in pdf_bytes_list:
        src = fitz.open(stream=raw, filetype="pdf")
        out.insert_pdf(src)
        src.close()
    res = out.tobytes(garbage=4, deflate=True)
    out.close()
    return res


def _parse_page_ranges(ranges_str: str, total_pages: int) -> list:
    groups = []
    for part in (ranges_str or "").split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            a, b = [int(x.strip()) for x in p.split("-", 1)]
            if a < 1 or b < a or b > total_pages:
                raise ValueError(f"Invalid range '{p}' for a {total_pages}-page PDF.")
            groups.append((a - 1, b - 1))
        else:
            n = int(p)
            if n < 1 or n > total_pages:
                raise ValueError(f"Page {n} is out of range (1–{total_pages}).")
            groups.append((n - 1, n - 1))
    if not groups:
        raise ValueError("Enter at least one valid page range, e.g. 1-3, 4-6.")
    return groups


def split_pdf(pdf_bytes: bytes, mode: str = "all", every_n: int = 1, ranges_str: str = "", base_name: str = "document") -> tuple:
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(src)
    if total == 0:
        src.close()
        raise ValueError("This PDF has no pages.")
    if mode == "every":
        step = max(1, int(every_n or 1))
        groups = [(i, min(i + step - 1, total - 1)) for i in range(0, total, step)]
    elif mode == "ranges":
        groups = _parse_page_ranges(ranges_str, total)
    else:
        groups = [(i, i) for i in range(total)]

    if len(groups) == 1:
        a, b = groups[0]
        out = fitz.open()
        out.insert_pdf(src, from_page=a, to_page=b)
        data = out.tobytes(garbage=4, deflate=True)
        out.close()
        src.close()
        return data, "application/pdf", f"{base_name}_p{a + 1}-{b + 1}.pdf"

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, (a, b) in enumerate(groups, start=1):
            out = fitz.open()
            out.insert_pdf(src, from_page=a, to_page=b)
            label = f"p{a + 1}" if a == b else f"p{a + 1}-{b + 1}"
            zf.writestr(f"{base_name}_part{idx:02d}_{label}.pdf", out.tobytes(garbage=4, deflate=True))
            out.close()
    src.close()
    return zip_buf.getvalue(), "application/zip", f"{base_name}_split.zip"


def transform_pdf_pages(pdf_bytes: bytes, page_ops: list) -> bytes:
    if not page_ops:
        raise ValueError("At least 1 page must remain in the PDF.")
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(src)
    out = fitz.open()
    for op in page_ops:
        idx = int(op["page"])
        rot = int(op.get("rotate", 0)) % 360
        if 0 <= idx < total:
            out.insert_pdf(src, from_page=idx, to_page=idx)
            if rot:
                p = out[-1]
                p.set_rotation((p.rotation + rot) % 360)
    if len(out) == 0:
        out.close()
        src.close()
        raise ValueError("No valid pages were selected.")
    res = out.tobytes(garbage=4, deflate=True)
    out.close()
    src.close()
    return res


def compress_pdf(pdf_bytes: bytes, level: str = "medium") -> bytes:
    max_dim, quality = {"low": (2000, 82), "medium": (1400, 62), "high": (1000, 42)}.get(level, (1400, 62))
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    seen = set()
    for page in doc:
        for img_info in page.get_images(full=True):
            xref, smask = img_info[0], img_info[1]
            if xref in seen or smask:
                continue
            seen.add(xref)
            try:
                raw = doc.extract_image(xref).get("image")
                if not raw or len(raw) < 12_000:
                    continue
                im = Image.open(io.BytesIO(raw))
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                w, h = im.size
                if max(w, h) > max_dim:
                    s = max_dim / float(max(w, h))
                    im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=quality, optimize=True)
                new_b = buf.getvalue()
                if len(new_b) < len(raw) * 0.92:
                    page.replace_image(xref, stream=new_b)
            except Exception:
                continue
    out_b = doc.tobytes(garbage=4, deflate=True, clean=True)
    doc.close()
    return out_b if len(out_b) < len(pdf_bytes) else pdf_bytes


def crop_pdf(pdf_bytes: bytes, left: float, top: float, right: float, bottom: float, scope: str = "all") -> bytes:
    l_f, t_f = max(0.0, min(0.95, float(left))), max(0.0, min(0.95, float(top)))
    r_f, b_f = max(l_f + 0.05, min(1.0, float(right))), max(t_f + 0.05, min(1.0, float(bottom)))
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    for idx in ([0] if scope == "first" else range(len(doc))):
        page = doc[idx]
        d = page.rect
        sel = fitz.Rect(d.x0 + l_f * d.width, d.y0 + t_f * d.height, d.x0 + r_f * d.width, d.y0 + b_f * d.height)
        unrot = (sel * page.derotation_matrix) & page.mediabox
        if not unrot.is_empty and unrot.width > 10 and unrot.height > 10:
            page.set_cropbox(unrot)
    out_b = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return out_b


def protect_pdf(pdf_bytes: bytes, user_password: str, owner_password: str = "", allow_print: bool = True, allow_copy: bool = True) -> bytes:
    if not user_password:
        raise ValueError("Please enter a password to protect this PDF.")
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    perm = fitz.PDF_PERM_ACCESSIBILITY | (fitz.PDF_PERM_PRINT if allow_print else 0) | (fitz.PDF_PERM_COPY if allow_copy else 0)
    out_b = doc.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=user_password, owner_pw=owner_password or user_password,
        permissions=perm, garbage=4, deflate=True,
    )
    doc.close()
    return out_b


def unlock_pdf(pdf_bytes: bytes, password: str) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted and not doc.authenticate(password or ""):
        doc.close()
        raise ValueError("Incorrect password. Please double-check and try again.")
    out_b = doc.tobytes(encryption=fitz.PDF_ENCRYPT_NONE, garbage=4, deflate=True)
    doc.close()
    return out_b


def images_to_pdf(image_bytes_list: list, page_size: str = "a4", margin_pt: float = 18.0) -> bytes:
    if not image_bytes_list:
        raise ValueError("Please upload at least one image.")
    sizes = {"a4": (595.0, 842.0), "letter": (612.0, 792.0)}
    margin = max(0.0, float(margin_pt or 0.0))
    doc = fitz.open()
    for raw in image_bytes_list:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        iw, ih = im.size
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=92, optimize=True)
        stream = buf.getvalue()
        if page_size in sizes:
            pw, ph = sizes[page_size]
            if iw > ih:
                pw, ph = ph, pw
            page = doc.new_page(width=pw, height=ph)
            aw, ah = max(20.0, pw - 2 * margin), max(20.0, ph - 2 * margin)
            s = min(aw / iw, ah / ih)
            dw, dh = iw * s, ih * s
            page.insert_image(fitz.Rect((pw - dw) / 2, (ph - dh) / 2, (pw + dw) / 2, (ph + dh) / 2), stream=stream, keep_proportion=False)
        else:
            s = 842.0 / float(max(iw, ih))
            pw, ph = iw * s + 2 * margin, ih * s + 2 * margin
            page = doc.new_page(width=round(pw, 2), height=round(ph, 2))
            page.insert_image(fitz.Rect(margin, margin, pw - margin, ph - margin), stream=stream, keep_proportion=False)
    out_b = doc.tobytes(deflate=True)
    doc.close()
    return out_b


def pdf_to_images(pdf_bytes: bytes, fmt: str = "jpg", dpi: int = 150, base_name: str = "document") -> tuple:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(doc)
    dpi_v = max(72, min(300, int(dpi or 150)))
    is_png = (fmt or "jpg").lower() == "png"
    ext, media = ("png", "image/png") if is_png else ("jpg", "image/jpeg")
    if total == 1:
        pix = doc[0].get_pixmap(dpi=dpi_v, alpha=False)
        data = pix.tobytes("png") if is_png else pix.tobytes("jpeg", jpg_quality=90)
        doc.close()
        return data, media, f"{base_name}_page1.{ext}"
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx in range(total):
            pix = doc[idx].get_pixmap(dpi=dpi_v, alpha=False)
            data = pix.tobytes("png") if is_png else pix.tobytes("jpeg", jpg_quality=90)
            zf.writestr(f"{base_name}_page_{idx + 1:02d}.{ext}", data)
    doc.close()
    return zip_buf.getvalue(), "application/zip", f"{base_name}_images.zip"


# ==============================================================================
# STEP B TOOLS (15 New Engines)
# ==============================================================================
def alternate_mix_pdfs(pdf1_bytes: bytes, pdf2_bytes: bytes, reverse_second: bool = False) -> bytes:
    """Interleaves pages from Odd PDF (File 1) and Even PDF (File 2)."""
    d1 = fitz.open(stream=pdf1_bytes, filetype="pdf")
    d2 = fitz.open(stream=pdf2_bytes, filetype="pdf")
    idx2 = list(range(len(d2) - 1, -1, -1)) if reverse_second else list(range(len(d2)))
    out = fitz.open()
    for i in range(max(len(d1), len(idx2))):
        if i < len(d1):
            out.insert_pdf(d1, from_page=i, to_page=i)
        if i < len(idx2):
            out.insert_pdf(d2, from_page=idx2[i], to_page=idx2[i])
    res = out.tobytes(garbage=4, deflate=True)
    out.close(); d1.close(); d2.close()
    return res


def split_in_half(pdf_bytes: bytes, direction: str = "vertical", right_to_left: bool = False) -> bytes:
    """Splits each spread into 2 clean pages vertically (left/right) or horizontally (top/bottom)."""
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    out = fitz.open()
    for idx in range(len(src)):
        r = src[idx].rect
        if direction == "horizontal":
            mid_y = r.y0 + r.height / 2.0
            halves = [fitz.Rect(r.x0, r.y0, r.x1, mid_y), fitz.Rect(r.x0, mid_y, r.x1, r.y1)]
        else:
            mid_x = r.x0 + r.width / 2.0
            left_r = fitz.Rect(r.x0, r.y0, mid_x, r.y1)
            right_r = fitz.Rect(mid_x, r.y0, r.x1, r.y1)
            halves = [right_r, left_r] if right_to_left else [left_r, right_r]
        for h_rect in halves:
            np = out.new_page(width=round(h_rect.width, 2), height=round(h_rect.height, 2))
            np.show_pdf_page(np.rect, src, idx, clip=h_rect)
    res = out.tobytes(garbage=4, deflate=True)
    out.close(); src.close()
    return res


def split_by_size(pdf_bytes: bytes, max_mb: float = 2.0, base_name: str = "document") -> tuple:
    """Breaks a PDF into chunks targeting max_mb megabytes per output file."""
    max_bytes = max(100_000, int(float(max_mb or 2.0) * 1024 * 1024))
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(src)
    if total == 0:
        src.close()
        raise ValueError("This PDF has no pages.")

    chunks, cur = [], []
    for idx in range(total):
        cand = cur + [idx]
        if len(cand) == 1:
            cur = cand
            continue
        tmp = fitz.open()
        for p in cand:
            tmp.insert_pdf(src, from_page=p, to_page=p)
        sz = len(tmp.tobytes(garbage=2, deflate=True))
        tmp.close()
        if sz <= max_bytes:
            cur = cand
        else:
            chunks.append(cur)
            cur = [idx]
    if cur:
        chunks.append(cur)

    if len(chunks) == 1:
        out = fitz.open()
        for p in chunks[0]:
            out.insert_pdf(src, from_page=p, to_page=p)
        data = out.tobytes(garbage=4, deflate=True)
        out.close(); src.close()
        return data, "application/pdf", f"{base_name}_part01.pdf"

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for c_idx, pages in enumerate(chunks, start=1):
            out = fitz.open()
            for p in pages:
                out.insert_pdf(src, from_page=p, to_page=p)
            zf.writestr(f"{base_name}_part{c_idx:02d}_p{pages[0]+1}-{pages[-1]+1}.pdf", out.tobytes(garbage=4, deflate=True))
            out.close()
    src.close()
    return zip_buf.getvalue(), "application/zip", f"{base_name}_split_by_size.zip"


def watermark_pdf(
    pdf_bytes: bytes,
    text: str = "CONFIDENTIAL",
    opacity: float = 0.28,
    font_size: int = 52,
    color_hex: str = "#dc2626",
    angle: float = 45.0,
    layout: str = "center",
) -> bytes:
    """Stamps a crisp transparent RGBA watermark across every PDF page."""
    label = (text or "").strip()
    if not label:
        raise ValueError("Please enter watermark text.")

    scale = 3.0
    px_size = max(24, min(360, int(float(font_size or 52) * scale)))
    font_path = resolve_font_file("gfont:Arimo", "arimo", True, False)
    try:
        font = ImageFont.truetype(font_path, px_size) if font_path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()

    dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    bbox = ImageDraw.Draw(dummy).textbbox((0, 0), label, font=font)
    tw, th = max(10, bbox[2] - bbox[0]), max(10, bbox[3] - bbox[1])
    pad = int(px_size * 0.35)
    canvas = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    rgba = _hex_to_rgba_int(color_hex, opacity)
    ImageDraw.Draw(canvas).text((pad - bbox[0], pad - bbox[1]), label, font=font, fill=rgba)

    rot = canvas.rotate(float(angle or 0.0), expand=True, resample=Image.Resampling.BICUBIC)
    crop_box = rot.getbbox()
    if crop_box:
        rot = rot.crop(crop_box)

    buf = io.BytesIO()
    rot.save(buf, format="PNG")
    wm_bytes = buf.getvalue()
    wm_w_pt, wm_h_pt = rot.width / scale, rot.height / scale

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    for page in doc:
        pw, ph = page.rect.width, page.rect.height
        if layout == "tile":
            cols, rows = 2, 3
            cw, ch = pw / cols, ph / rows
            fit = min(1.0, (cw * 0.78) / max(wm_w_pt, 1.0), (ch * 0.78) / max(wm_h_pt, 1.0))
            dw, dh = wm_w_pt * fit, wm_h_pt * fit
            for r_i in range(rows):
                for c_i in range(cols):
                    cx, cy = (c_i + 0.5) * cw, (r_i + 0.5) * ch
                    page.insert_image(fitz.Rect(cx - dw / 2, cy - dh / 2, cx + dw / 2, cy + dh / 2), stream=wm_bytes, keep_proportion=False, overlay=True)
        else:
            fit = min(1.0, (pw * 0.84) / max(wm_w_pt, 1.0), (ph * 0.84) / max(wm_h_pt, 1.0))
            dw, dh = wm_w_pt * fit, wm_h_pt * fit
            cx = pw / 2.0
            cy = ph * 0.16 if layout == "top" else (ph * 0.84 if layout == "bottom" else ph / 2.0)
            page.insert_image(fitz.Rect(cx - dw / 2, cy - dh / 2, cx + dw / 2, cy + dh / 2), stream=wm_bytes, keep_proportion=False, overlay=True)

    out_b = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return out_b


def flatten_pdf(pdf_bytes: bytes, mode: str = "forms", dpi: int = 160) -> bytes:
    """Locks forms/annotations ('forms') or bakes entire pages into uneditable images ('raster')."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if mode == "forms" and hasattr(doc, "bake"):
        try:
            doc.bake(annots=True, widgets=True)
            out_b = doc.tobytes(garbage=4, deflate=True)
            doc.close()
            return out_b
        except Exception:
            pass

    out = fitz.open()
    dpi_v = max(100, min(250, int(dpi or 160)))
    for page in doc:
        r = page.rect
        pix = page.get_pixmap(dpi=dpi_v, alpha=False)
        np = out.new_page(width=r.width, height=r.height)
        np.insert_image(np.rect, stream=pix.tobytes("jpeg", jpg_quality=90), keep_proportion=False)
    out_b = out.tobytes(garbage=4, deflate=True)
    out.close(); doc.close()
    return out_b


def pdf_to_text(pdf_bytes: bytes, include_headers: bool = True) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    parts = []
    for idx, page in enumerate(doc):
        txt = (page.get_text("text") or "").strip()
        if include_headers:
            parts.append(f"=== Page {idx + 1} ===\n{txt}")
        else:
            parts.append(txt)
    doc.close()
    joined = "\n\n".join(parts).strip() + "\n"
    return joined.encode("utf-8")


def pdf_to_excel(pdf_bytes: bytes, fmt: str = "csv", base_name: str = "document") -> tuple:
    """Extracts PDF tables via PyMuPDF find_tables() into Excel-ready CSV or native XLSX."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    all_tables = []

    for idx, page in enumerate(doc):
        page_rows = []
        if hasattr(page, "find_tables"):
            try:
                tf = page.find_tables()
                for t in (tf.tables if tf else []):
                    extracted = t.extract()
                    if extracted:
                        page_rows.extend([[("" if c is None else str(c).replace("\n", " ").strip()) for c in row] for row in extracted])
                        page_rows.append([])
            except Exception:
                pass
        if not page_rows:
            for line in (page.get_text("text") or "").splitlines():
                clean = line.strip()
                if clean:
                    cols = [c.strip() for c in re.split(r"\t+|\s{2,}", clean)]
                    page_rows.append(cols)
        if page_rows:
            all_tables.append((f"Page_{idx + 1}", page_rows))
    doc.close()

    if not all_tables:
        raise ValueError("No selectable text or tables found. Run AI OCR in the PDF Editor first if this is a scan.")

    if (fmt or "csv").lower() == "xlsx":
        try:
            import openpyxl
        except ImportError as exc:
            raise ValueError("For native .xlsx files, run once in VS Code terminal: pip install openpyxl (or pick CSV — works right now!).") from exc
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        for sheet_name, rows in all_tables:
            ws = wb.create_sheet(title=sheet_name[:31])
            for row in rows:
                ws.append(row)
        out_buf = io.BytesIO()
        wb.save(out_buf)
        return out_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{base_name}_tables.xlsx"

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    for sheet_name, rows in all_tables:
        if len(all_tables) > 1:
            writer.writerow([f"--- {sheet_name} ---"])
        writer.writerows(rows)
    return ("\ufeff" + csv_buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", f"{base_name}_tables.csv"


def pdf_to_word(pdf_bytes: bytes) -> bytes:
    """Converts PDF to editable .docx using pdf2docx (optional install)."""
    try:
        from pdf2docx import Converter
    except ImportError as exc:
        raise ValueError("To enable PDF to Word (.docx), run once in VS Code terminal: pip install pdf2docx") from exc

    with tempfile.TemporaryDirectory() as tmpdir:
        in_pdf = os.path.join(tmpdir, "in.pdf")
        out_docx = os.path.join(tmpdir, "out.docx")
        with open(in_pdf, "wb") as f:
            f.write(pdf_bytes)
        cv = Converter(in_pdf)
        try:
            cv.convert(out_docx)
        finally:
            cv.close()
        with open(out_docx, "rb") as f:
            return f.read()


def add_page_numbers(
    pdf_bytes: bytes,
    position: str = "bottom-center",
    fmt: str = "Page {n} of {total}",
    start_num: int = 1,
    font_size: float = 10.0,
    color_hex: str = "#334155",
    margin: float = 24.0,
) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(doc)
    fs = max(6.0, min(36.0, float(font_size or 10.0)))
    m = max(10.0, float(margin or 24.0))
    rgb = _hex_to_rgb_float(color_hex)
    f_obj = fitz.Font("helv")

    for idx, page in enumerate(doc):
        r = page.rect
        n = int(start_num or 1) + idx
        label = (fmt or "Page {n} of {total}").replace("{n}", str(n)).replace("{total}", str(total + int(start_num or 1) - 1))
        tw = f_obj.text_length(label, fontsize=fs)

        if "left" in position:
            x = r.x0 + m
        elif "right" in position:
            x = r.x1 - m - tw
        else:
            x = r.x0 + (r.width - tw) / 2.0

        y = (r.y0 + m + fs * 0.8) if position.startswith("top") else (r.y1 - m)
        page.insert_text(fitz.Point(x, y), label, fontsize=fs, fontname="helv", color=rgb, overlay=True)

    out_b = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return out_b


def add_header_footer(
    pdf_bytes: bytes,
    header_left: str = "",
    header_center: str = "",
    header_right: str = "",
    footer_left: str = "",
    footer_center: str = "",
    footer_right: str = "",
    bates_prefix: str = "",
    bates_start: int = 1,
    bates_digits: int = 6,
    font_size: float = 9.5,
    color_hex: str = "#334155",
    margin: float = 22.0,
) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(doc)
    fs = max(6.0, min(30.0, float(font_size or 9.5)))
    m = max(10.0, float(margin or 22.0))
    rgb = _hex_to_rgb_float(color_hex)
    f_obj = fitz.Font("helv")
    today = datetime.now().strftime("%d %b %Y")
    digits = max(3, min(10, int(bates_digits or 6)))

    slots_raw = {
        "top-left": header_left, "top-center": header_center, "top-right": header_right,
        "bottom-left": footer_left, "bottom-center": footer_center, "bottom-right": footer_right,
    }
    if bates_prefix and not any("{bates}" in (v or "") for v in slots_raw.values()):
        slots_raw["bottom-right"] = (slots_raw["bottom-right"] + " {bates}").strip()

    for idx, page in enumerate(doc):
        r = page.rect
        bates_val = f"{bates_prefix}{int(bates_start or 1) + idx:0{digits}d}"
        for pos, tmpl in slots_raw.items():
            txt = (tmpl or "").strip()
            if not txt:
                continue
            txt = (
                txt.replace("{page}", str(idx + 1))
                .replace("{n}", str(idx + 1))
                .replace("{total}", str(total))
                .replace("{date}", today)
                .replace("{bates}", bates_val)
            )
            tw = f_obj.text_length(txt, fontsize=fs)
            if pos.endswith("left"):
                x = r.x0 + m
            elif pos.endswith("right"):
                x = r.x1 - m - tw
            else:
                x = r.x0 + (r.width - tw) / 2.0
            y = (r.y0 + m + fs * 0.8) if pos.startswith("top") else (r.y1 - m)
            page.insert_text(fitz.Point(x, y), txt, fontsize=fs, fontname="helv", color=rgb, overlay=True)

    out_b = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return out_b


def grayscale_pdf(pdf_bytes: bytes, dpi: int = 150) -> bytes:
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    out = fitz.open()
    dpi_v = max(100, min(250, int(dpi or 150)))
    for page in src:
        r = page.rect
        pix = page.get_pixmap(dpi=dpi_v, colorspace=fitz.csGRAY, alpha=False)
        np = out.new_page(width=r.width, height=r.height)
        np.insert_image(np.rect, stream=pix.tobytes("jpeg", jpg_quality=88), keep_proportion=False)
    out_b = out.tobytes(garbage=4, deflate=True)
    out.close(); src.close()
    return out_b


def n_up_pdf(pdf_bytes: bytes, per_sheet: int = 2, page_size: str = "a4", orientation: str = "auto", draw_border: bool = True) -> bytes:
    """Places 2, 4, or 6 vector pages cleanly onto each output sheet."""
    grid_map = {2: (2, 1), 4: (2, 2), 6: (3, 2)}
    cols, rows = grid_map.get(int(per_sheet or 2), (2, 1))
    pw, ph = {"a4": (595.0, 842.0), "letter": (612.0, 792.0)}.get(page_size, (595.0, 842.0))
    if orientation == "landscape" or (orientation == "auto" and cols > rows):
        pw, ph = ph, pw

    outer, gap = 22.0, 12.0
    cw = (pw - 2 * outer - (cols - 1) * gap) / cols
    ch = (ph - 2 * outer - (rows - 1) * gap) / rows

    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    out = fitz.open()
    per_page = cols * rows

    for start in range(0, len(src), per_page):
        sheet = out.new_page(width=pw, height=ph)
        for slot in range(per_page):
            pno = start + slot
            if pno >= len(src):
                break
            r_i, c_i = divmod(slot, cols)
            x0 = outer + c_i * (cw + gap)
            y0 = outer + r_i * (ch + gap)
            cell = fitz.Rect(x0, y0, x0 + cw, y0 + ch)
            sheet.show_pdf_page(cell, src, pno, keep_proportion=True)
            if draw_border:
                sheet.draw_rect(cell, color=(0.78, 0.81, 0.85), width=0.6)

    out_b = out.tobytes(garbage=4, deflate=True)
    out.close(); src.close()
    return out_b


def remove_annotations(pdf_bytes: bytes, remove_comments: bool = True, remove_links: bool = False, remove_forms: bool = False) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    for page in doc:
        if remove_comments:
            for a in list(page.annots() or []):
                try:
                    page.delete_annot(a)
                except Exception:
                    pass
        if remove_links:
            for lk in list(page.get_links() or []):
                try:
                    page.delete_link(lk)
                except Exception:
                    pass
        if remove_forms:
            for w in list(page.widgets() or []):
                try:
                    page.delete_widget(w)
                except Exception:
                    pass
    out_b = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return out_b


def resize_pdf(pdf_bytes: bytes, target_size: str = "a4", margin_pt: float = 0.0) -> bytes:
    sizes = {
        "a4": (595.0, 842.0), "letter": (612.0, 792.0), "legal": (612.0, 1008.0),
        "a3": (842.0, 1191.0), "a5": (420.0, 595.0),
    }
    base_w, base_h = sizes.get((target_size or "a4").lower(), (595.0, 842.0))
    m = max(0.0, float(margin_pt or 0.0))

    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    out = fitz.open()
    for idx in range(len(src)):
        sr = src[idx].rect
        pw, ph = (base_h, base_w) if sr.width > sr.height else (base_w, base_h)
        np = out.new_page(width=pw, height=ph)
        np.show_pdf_page(fitz.Rect(m, m, pw - m, ph - m), src, idx, keep_proportion=True)
    out_b = out.tobytes(garbage=4, deflate=True)
    out.close(); src.close()
    return out_b


def repair_pdf(pdf_bytes: bytes) -> bytes:
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        out_b = doc.tobytes(garbage=4, deflate=True, clean=True)
        doc.close()
        return out_b
    except Exception as exc:
        raise ValueError(f"This file is too severely corrupted to repair automatically ({exc}).") from exc