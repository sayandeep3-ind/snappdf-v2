import os
import json
import uuid
import time
from typing import List, Optional
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.responses import HTMLResponse, Response, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from pdf_engine import (
    parse_pdf,
    apply_edits_to_pdf,
    list_available_fonts,
    render_page_to_bgr,
    convert_image_to_pdf,
)
from font_manager import FONTS_DIR, fetch_google_font_ttf, _clean_family_name
from ocr_engine import run_ocr_on_page
from ai_engine import get_ai_status, rewrite_text_ai, chat_with_page_ai, read_handwriting_ai
from tools_catalog import BRAND, TOOLS_BY_SLUG, get_catalog_payload
from tools_engine import (
    render_pdf_preview,
    merge_pdfs,
    split_pdf,
    transform_pdf_pages,
    compress_pdf,
    crop_pdf,
    protect_pdf,
    unlock_pdf,
    images_to_pdf,
    pdf_to_images,
    alternate_mix_pdfs,
    split_in_half,
    split_by_size,
    watermark_pdf,
    flatten_pdf,
    pdf_to_text,
    pdf_to_excel,
    pdf_to_word,
    add_page_numbers,
    add_header_footer,
    grayscale_pdf,
    n_up_pdf,
    remove_annotations,
    resize_pdf,
    repair_pdf,
)

app = FastAPI(title=BRAND["name"])
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

PDF_STORE = {}
def _cleanup_expired_pdfs(ttl_seconds: int = 1800):
    now = time.time()
    expired = [k for k, v in PDF_STORE.items() if now - v.get("created_at", now) > ttl_seconds]
    for k in expired:
        PDF_STORE.pop(k, None)
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")
EDITOR_HTML_PATH = os.path.join(FRONTEND_DIR, "index.html")
HOME_HTML_PATH = os.path.join(FRONTEND_DIR, "home.html")
TOOL_HTML_PATH = os.path.join(FRONTEND_DIR, "tool.html")
AI_SIDEBAR_JS_PATH = os.path.join(FRONTEND_DIR, "ai_sidebar.js")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")

FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#16a34a"/>'
    '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
    'fill="#fff" font-family="Arial,sans-serif" font-weight="800" font-size="26">PDF</text></svg>'
)


def _brand_logo_html() -> str:
    name, accent = BRAND["name"], BRAND.get("accent_part", "")
    if accent and accent in name:
        pre, suf = name.split(accent, 1)
        return f"{pre}<span>{accent}</span>{suf}"
    return name


def _serve_editor_html() -> str:
    with open(EDITOR_HTML_PATH, "r", encoding="utf-8") as f:
        html = f.read()
    back_link = (
        '<a href="/" class="btn" style="text-decoration:none;background:#f0fdf4;'
        'border-color:#86efac;color:#15803d;margin-right:2px;">← All Tools</a>'
        f'<div class="brand">{_brand_logo_html()}</div>'
    )
    html = html.replace('<div class="brand">Snap<span>PDF</span> v2</div>', back_link, 1)
    if "ai_sidebar.js" not in html:
        html = html.replace("</body>", '  <script src="/assets/ai_sidebar.js"></script>\n</body>', 1)
    return html


@app.get("/favicon.ico")
def favicon():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")


@app.get("/assets/ai_sidebar.js")
def serve_ai_sidebar_js():
    return FileResponse(AI_SIDEBAR_JS_PATH, media_type="application/javascript")


@app.get("/", response_class=HTMLResponse)
def serve_home():
    with open(HOME_HTML_PATH, "r", encoding="utf-8") as f:
        return f.read().replace("__BRAND_NAME__", BRAND["name"])


@app.get("/pdf-editor", response_class=HTMLResponse)
@app.get("/sign-pdf", response_class=HTMLResponse)
@app.get("/ocr-pdf", response_class=HTMLResponse)
@app.get("/deskew-pdf", response_class=HTMLResponse)
@app.get("/handwriting-reader", response_class=HTMLResponse)
def serve_full_editor():
    return _serve_editor_html()


@app.get("/api/catalog")
def get_catalog():
    return get_catalog_payload()


# ==============================================================================
# GEMINI AI SIDEBAR & HANDWRITING READER APIs
# ==============================================================================
@app.get("/api/ai/status")
def api_ai_status():
    return get_ai_status()


@app.post("/api/ai/rewrite")
async def api_ai_rewrite(
    text: str = Form(...),
    action: str = Form("fix_grammar"),
    target_lang: str = Form("English"),
    custom_prompt: str = Form(""),
    x_gemini_key: Optional[str] = Header(default=""),
):
    try:
        return rewrite_text_ai(text, action=action, target_lang=target_lang, custom_prompt=custom_prompt, api_key=x_gemini_key or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/ai/chat")
async def api_ai_chat(
    file_id: str = Form(...),
    page_num: int = Form(0),
    question: str = Form(...),
    ocr_text: str = Form(""),
    x_gemini_key: Optional[str] = Header(default=""),
):
    if file_id not in PDF_STORE:
        raise HTTPException(status_code=404, detail="Session expired. Please re-upload your file.")
    try:
        return chat_with_page_ai(PDF_STORE[file_id]["bytes"], page_num, question, ocr_text=ocr_text, api_key=x_gemini_key or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/ai/handwriting")
async def api_ai_handwriting(
    file_id: str = Form(""),
    page_num: int = Form(0),
    mode: str = Form("clean"),
    language_hint: str = Form("Auto"),
    file: Optional[UploadFile] = File(default=None),
    x_gemini_key: Optional[str] = Header(default=""),
):
    img_bytes = await file.read() if file else None
    pdf_bytes = None
    if not img_bytes:
        if not file_id or file_id not in PDF_STORE:
            raise HTTPException(status_code=400, detail="Open a PDF/photo in the editor or upload a handwritten photo directly.")
        pdf_bytes = PDF_STORE[file_id]["bytes"]
    try:
        return read_handwriting_ai(
            image_bytes=img_bytes, pdf_bytes=pdf_bytes, page_num=page_num,
            mode=mode, language_hint=language_hint, api_key=x_gemini_key or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ==============================================================================
# FULL EDITOR APIs (Untouched)
# ==============================================================================
@app.get("/api/fonts")
def get_fonts():
    return list_available_fonts()


@app.post("/api/fonts/load")
def load_google_font(family: str = Form(...)):
    clean = _clean_family_name(family)
    if not clean:
        raise HTTPException(status_code=400, detail="Enter a valid Google Font name.")
    if not fetch_google_font_ttf(clean, False, False):
        raise HTTPException(status_code=404, detail=f"Could not find Google Font '{clean}'.")
    fetch_google_font_ttf(clean, True, False)
    return {"ok": True, "family": clean, "value": f"gfont:{clean}", "catalog": list_available_fonts()}


@app.get("/api/fonts/custom/{filename}")
def serve_custom_font(filename: str):
    safe = os.path.basename(filename)
    full = os.path.join(FONTS_DIR, safe)
    if not os.path.isfile(full) or not safe.lower().endswith((".ttf", ".otf")):
        raise HTTPException(status_code=404, detail="Custom font not found.")
    return FileResponse(full, media_type="font/otf" if safe.lower().endswith(".otf") else "font/ttf")


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    raw = await file.read()
    filename = file.filename or "document.pdf"
    stem, ext = os.path.splitext(filename)
    is_img = False
    if raw.startswith(b"%PDF"):
        pdf_bytes, stored = raw, (f"{stem}.pdf" if ext.lower() != ".pdf" else filename)
    elif ext.lower() in IMAGE_EXTS or (file.content_type or "").startswith("image/"):
        try:
            pdf_bytes, stored, is_img = convert_image_to_pdf(raw), f"{stem}.pdf", True
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not open picture: {exc}")
    else:
        raise HTTPException(status_code=400, detail="Upload a valid PDF or picture.")

        _cleanup_expired_pdfs()
    fid = str(uuid.uuid4())
    PDF_STORE[fid] = {"bytes": pdf_bytes, "filename": stored, "ocr_pages": {}, "created_at": time.time()}
    parsed = parse_pdf(pdf_bytes, is_image_upload=is_img)
    parsed.update({"file_id": fid, "filename": stored, "is_image_upload": is_img})
    return parsed


@app.post("/api/ocr")
async def run_page_ocr(
    file_id: str = Form(...), page_num: int = Form(...),
    auto_deskew: bool = Form(True), auto_flatten: bool = Form(True), fix_shadows: bool = Form(True),
):
    if file_id not in PDF_STORE:
        raise HTTPException(status_code=404, detail="Session expired. Please re-upload your file.")
    entry = PDF_STORE[file_id]
    try:
        bgr, w_pt, h_pt = render_page_to_bgr(entry["bytes"], page_num, dpi=200)
        ocr = run_ocr_on_page(bgr, w_pt, h_pt, page_num, auto_deskew=auto_deskew, auto_flatten=auto_flatten, fix_shadows=fix_shadows)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"OCR failed: {exc}")
    for sp in ocr["spans"]:
        sp["matched_cloud_font"] = "Arimo"
    entry["ocr_pages"][page_num] = {"img_bgr": ocr["img_bgr"], "img_w": ocr["img_w"], "img_h": ocr["img_h"], "spans": ocr["spans"]}
    return {
        "page_num": page_num, "image": ocr["image_b64"], "spans": ocr["spans"],
        "skew_angle": ocr["skew_angle"], "flattened": ocr["flattened"],
        "shadows_fixed": ocr["shadows_fixed"], "notes": ocr["notes"], "is_ocr_ready": True,
    }


@app.post("/api/apply")
async def apply_changes(
    file_id: str = Form(...), edits_json: str = Form("[]"), new_texts_json: str = Form("[]"),
    whiteouts_json: str = Form("[]"), images_json: str = Form("[]"),
):
    if file_id not in PDF_STORE:
        raise HTTPException(status_code=404, detail="Session expired. Please re-upload your file.")
    entry = PDF_STORE[file_id]
    out = apply_edits_to_pdf(
        entry["bytes"], json.loads(edits_json), json.loads(new_texts_json),
        ocr_pages=entry.get("ocr_pages", {}), whiteouts=json.loads(whiteouts_json), images=json.loads(images_json),
    )
    stem, _ = os.path.splitext(entry["filename"])
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="Edited_{stem}.pdf"'})


# ==============================================================================
# STEP A + STEP B TOOL APIs
# ==============================================================================
@app.post("/api/tools/preview")
async def api_tool_preview(file: UploadFile = File(...), first_only: bool = Form(False)):
    raw = await file.read()
    if not raw.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Please upload a valid PDF file.")
    try:
        return render_pdf_preview(raw, scale=1.3 if first_only else 0.45, first_page_only=first_only)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}")


@app.post("/api/tools/merge")
async def api_tool_merge(files: List[UploadFile] = File(...)):
    pdfs = []
    for f in files:
        raw = await f.read()
        if not raw.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail=f"'{f.filename}' is not a valid PDF.")
        pdfs.append(raw)
    try:
        return Response(content=merge_pdfs(pdfs), media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="Merged_Document.pdf"'})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/tools/alternate-mix")
async def api_tool_alternate_mix(file1: UploadFile = File(...), file2: UploadFile = File(...), reverse_second: bool = Form(False)):
    b1, b2 = await file1.read(), await file2.read()
    if not b1.startswith(b"%PDF") or not b2.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Both files must be valid PDFs.")
    return Response(content=alternate_mix_pdfs(b1, b2, reverse_second=reverse_second), media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="Mixed_Document.pdf"'})


@app.post("/api/tools/split")
async def api_tool_split(file: UploadFile = File(...), mode: str = Form("all"), every_n: int = Form(1), ranges: str = Form("")):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        data, media, name = split_pdf(raw, mode=mode, every_n=every_n, ranges_str=ranges, base_name=stem)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/tools/split-half")
async def api_tool_split_half(file: UploadFile = File(...), direction: str = Form("vertical"), right_to_left: bool = Form(False)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    return Response(content=split_in_half(raw, direction=direction, right_to_left=right_to_left), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_halves.pdf"'})


@app.post("/api/tools/split-size")
async def api_tool_split_size(file: UploadFile = File(...), max_mb: float = Form(2.0)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        data, media, name = split_by_size(raw, max_mb=max_mb, base_name=stem)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/tools/transform")
async def api_tool_transform(file: UploadFile = File(...), ops_json: str = Form(...), suffix: str = Form("updated")):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        out = transform_pdf_pages(raw, json.loads(ops_json))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_{suffix}.pdf"'})


@app.post("/api/tools/compress")
async def api_tool_compress(file: UploadFile = File(...), level: str = Form("medium")):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    out = compress_pdf(raw, level=level)
    return Response(
        content=out, media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{stem}_compressed.pdf"',
            "X-Orig-Size": str(len(raw)), "X-New-Size": str(len(out)),
            "Access-Control-Expose-Headers": "X-Orig-Size, X-New-Size",
        },
    )


@app.post("/api/tools/crop")
async def api_tool_crop(file: UploadFile = File(...), left: float = Form(...), top: float = Form(...), right: float = Form(...), bottom: float = Form(...), scope: str = Form("all")):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    return Response(content=crop_pdf(raw, left, top, right, bottom, scope=scope), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_cropped.pdf"'})


@app.post("/api/tools/protect")
async def api_tool_protect(file: UploadFile = File(...), password: str = Form(...), allow_print: bool = Form(True), allow_copy: bool = Form(True)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        out = protect_pdf(raw, user_password=password, allow_print=allow_print, allow_copy=allow_copy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_protected.pdf"'})


@app.post("/api/tools/unlock")
async def api_tool_unlock(file: UploadFile = File(...), password: str = Form("")):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        out = unlock_pdf(raw, password=password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_unlocked.pdf"'})


@app.post("/api/tools/watermark")
async def api_tool_watermark(
    file: UploadFile = File(...), text: str = Form("CONFIDENTIAL"),
    opacity: float = Form(0.28), font_size: int = Form(52),
    color: str = Form("#dc2626"), angle: float = Form(45.0), layout: str = Form("center"),
):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        out = watermark_pdf(raw, text=text, opacity=opacity, font_size=font_size, color_hex=color, angle=angle, layout=layout)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_watermarked.pdf"'})


@app.post("/api/tools/flatten")
async def api_tool_flatten(file: UploadFile = File(...), mode: str = Form("forms"), dpi: int = Form(160)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    return Response(content=flatten_pdf(raw, mode=mode, dpi=dpi), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_flattened.pdf"'})


@app.post("/api/tools/pdf-to-text")
async def api_tool_pdf_to_text(file: UploadFile = File(...), include_headers: bool = Form(True)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    return Response(content=pdf_to_text(raw, include_headers=include_headers), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}.txt"'})


@app.post("/api/tools/pdf-to-excel")
async def api_tool_pdf_to_excel(file: UploadFile = File(...), fmt: str = Form("csv")):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        data, media, name = pdf_to_excel(raw, fmt=fmt, base_name=stem)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/tools/pdf-to-word")
async def api_tool_pdf_to_word(file: UploadFile = File(...)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        out = pdf_to_word(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(
        content=out,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
    )


@app.post("/api/tools/page-numbers")
async def api_tool_page_numbers(
    file: UploadFile = File(...), position: str = Form("bottom-center"),
    fmt: str = Form("Page {n} of {total}"), start_num: int = Form(1),
    font_size: float = Form(10.0), color: str = Form("#334155"),
):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    out = add_page_numbers(raw, position=position, fmt=fmt, start_num=start_num, font_size=font_size, color_hex=color)
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_numbered.pdf"'})


@app.post("/api/tools/header-footer")
async def api_tool_header_footer(
    file: UploadFile = File(...),
    header_left: str = Form(""), header_center: str = Form(""), header_right: str = Form(""),
    footer_left: str = Form(""), footer_center: str = Form(""), footer_right: str = Form(""),
    bates_prefix: str = Form(""), bates_start: int = Form(1), bates_digits: int = Form(6),
    font_size: float = Form(9.5), color: str = Form("#334155"),
):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    out = add_header_footer(
        raw, header_left=header_left, header_center=header_center, header_right=header_right,
        footer_left=footer_left, footer_center=footer_center, footer_right=footer_right,
        bates_prefix=bates_prefix, bates_start=bates_start, bates_digits=bates_digits,
        font_size=font_size, color_hex=color,
    )
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_stamped.pdf"'})


@app.post("/api/tools/grayscale")
async def api_tool_grayscale(file: UploadFile = File(...), dpi: int = Form(150)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    return Response(content=grayscale_pdf(raw, dpi=dpi), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_grayscale.pdf"'})


@app.post("/api/tools/n-up")
async def api_tool_n_up(file: UploadFile = File(...), per_sheet: int = Form(2), page_size: str = Form("a4"), orientation: str = Form("auto"), draw_border: bool = Form(True)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    out = n_up_pdf(raw, per_sheet=per_sheet, page_size=page_size, orientation=orientation, draw_border=draw_border)
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_{per_sheet}up.pdf"'})


@app.post("/api/tools/remove-annotations")
async def api_tool_remove_annots(file: UploadFile = File(...), remove_comments: bool = Form(True), remove_links: bool = Form(False), remove_forms: bool = Form(False)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    out = remove_annotations(raw, remove_comments=remove_comments, remove_links=remove_links, remove_forms=remove_forms)
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_clean.pdf"'})


@app.post("/api/tools/resize")
async def api_tool_resize(file: UploadFile = File(...), target_size: str = Form("a4"), margin: float = Form(0.0)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    return Response(content=resize_pdf(raw, target_size=target_size, margin_pt=margin), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_{target_size}.pdf"'})


@app.post("/api/tools/repair")
async def api_tool_repair(file: UploadFile = File(...)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        out = repair_pdf(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{stem}_repaired.pdf"'})


@app.post("/api/tools/jpg-to-pdf")
async def api_tool_jpg_to_pdf(files: List[UploadFile] = File(...), page_size: str = Form("a4"), margin: float = Form(18.0)):
    try:
        out = images_to_pdf([await f.read() for f in files], page_size=page_size, margin_pt=margin)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Conversion failed: {exc}")
    return Response(content=out, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="Images_Combined.pdf"'})


@app.post("/api/tools/pdf-to-jpg")
async def api_tool_pdf_to_jpg(file: UploadFile = File(...), fmt: str = Form("jpg"), dpi: int = Form(150)):
    raw, stem = await file.read(), os.path.splitext(file.filename or "document")[0]
    try:
        data, media, name = pdf_to_images(raw, fmt=fmt, dpi=dpi, base_name=stem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Conversion failed: {exc}")
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ==============================================================================
# DYNAMIC DEDICATED TOOL WEBPAGE ROUTE (Must remain at bottom)
# ==============================================================================
@app.get("/{tool_slug}", response_class=HTMLResponse)
def serve_tool_page(tool_slug: str):
    tool = TOOLS_BY_SLUG.get(tool_slug)
    if not tool:
        raise HTTPException(status_code=404, detail="Tool page not found.")
    if tool.get("editor_route"):
        return _serve_editor_html()
    with open(TOOL_HTML_PATH, "r", encoding="utf-8") as f:
        html = f.read()
    return (
        html.replace("__TOOL_SLUG__", tool_slug)
        .replace("__TOOL_TITLE__", f"{tool['name']} — {BRAND['name']}")
        .replace("__TOOL_DESC__", tool["short"])
    )