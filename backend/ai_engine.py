import os
import io
import fitz  # PyMuPDF
from PIL import Image, ImageOps

DEFAULT_MODELS = [
    "gemini-helium",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
]


def _get_api_key(user_key: str = "") -> str:
    key = (user_key or "").strip() or os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
    if not key:
        raise ValueError("No Gemini API key found. Click the 🔑 Key button in the sidebar and paste your free Google AI Studio key.")
    return key


def get_ai_status() -> dict:
    sdk_ready = True
    try:
        from google import genai  # noqa: F401
    except ImportError:
        sdk_ready = False
    has_server_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    return {
        "sdk_ready": sdk_ready,
        "has_server_key": has_server_key,
        "default_model": os.environ.get("GEMINI_MODEL", DEFAULT_MODELS[0]),
    }


def _call_gemini(contents, api_key: str = "", system_instruction: str = "", temperature: float = 0.25, preferred_model: str = "") -> tuple:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("Gemini SDK not installed. Run: pip install --upgrade google-genai") from exc

    key = _get_api_key(api_key)
    client = genai.Client(api_key=key)

    models_to_try = []
    for m in [preferred_model, os.environ.get("GEMINI_MODEL", "")] + DEFAULT_MODELS:
        m = (m or "").strip()
        if m and m not in models_to_try:
            models_to_try.append(m)

    config = types.GenerateContentConfig(
        temperature=temperature,
        system_instruction=system_instruction or None,
    )

    last_err = None
    try:
        for model_id in models_to_try:
            try:
                resp = client.models.generate_content(model=model_id, contents=contents, config=config)
                text = (getattr(resp, "text", None) or "").strip()
                if text:
                    return text, model_id
                last_err = RuntimeError("Gemini returned an empty response.")
            except Exception as exc:
                msg = str(exc)
                low = msg.lower()
                # Stop immediately on bad API key or rate-limit errors
                if any(k in low for k in ("api_key_invalid", "api key not valid", "permission_denied", "403", "401")):
                    raise ValueError("Invalid Gemini API key. Double-check your key in Google AI Studio.") from exc
                if "429" in low or "resource_exhausted" in low or "quota" in low:
                    raise ValueError("Rate limit reached on your API key. Wait a few seconds and try again.") from exc
                # Try next fallback model if this model name isn't enabled on the key
                if any(k in low for k in ("not found", "404", "not supported", "deprecated")):
                    last_err = exc
                    continue
                raise RuntimeError(f"Gemini error: {msg}") from exc
    finally:
        try:
            client.close()
        except Exception:
            pass

    raise RuntimeError(f"Could not reach any Gemini model ({last_err}).")


def _pdf_page_to_png_bytes(pdf_bytes: bytes, page_num: int, dpi: int = 200) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if page_num < 0 or page_num >= len(doc):
        doc.close()
        raise ValueError(f"Page {page_num + 1} does not exist.")
    pix = doc[page_num].get_pixmap(dpi=dpi, alpha=False)
    data = pix.tobytes("png")
    doc.close()
    return data


def _normalize_image_to_png(raw_bytes: bytes) -> bytes:
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes)))
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGB")
    max_side = 2000
    if max(im.size) > max_side:
        s = max_side / float(max(im.size))
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _extract_page_text(pdf_bytes: bytes, page_num: int) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if page_num < 0 or page_num >= len(doc):
        doc.close()
        return ""
    txt = (doc[page_num].get_text("text") or "").strip()
    doc.close()
    return txt


def rewrite_text_ai(
    text: str,
    action: str = "fix_grammar",
    target_lang: str = "English",
    custom_prompt: str = "",
    api_key: str = "",
) -> dict:
    src = (text or "").strip()
    if not src:
        raise ValueError("Select a text box on the PDF or type some text first.")

    prompts = {
        "fix_grammar": "Fix spelling, punctuation, and grammar while keeping the exact meaning and similar length.",
        "make_formal": "Rewrite this text in a clear, professional, formal business tone.",
        "make_friendly": "Rewrite this text in a warm, natural, polite tone.",
        "shorten_to_fit": "Shorten this text by about 25-35% so it fits tightly inside a narrow PDF box without losing key facts or numbers.",
        "expand": "Expand this text slightly to be clearer and more complete (1-2 concise sentences).",
        "translate": f"Translate this text accurately and naturally into {target_lang or 'English'}.",
        "custom": (custom_prompt or "Improve this text cleanly.").strip(),
    }
    instruction = prompts.get(action, prompts["fix_grammar"])
    sys_msg = (
        "You are an in-place PDF text editor assistant. "
        "Return ONLY the rewritten replacement text—no quotes, no markdown bold/bullets, and no explanations."
    )
    prompt = f"Task: {instruction}\n\nOriginal text:\n{src}"
    result, model_used = _call_gemini(prompt, api_key=api_key, system_instruction=sys_msg, temperature=0.2)
    return {"result": result, "model": model_used}


def chat_with_page_ai(
    pdf_bytes: bytes,
    page_num: int,
    question: str,
    ocr_text: str = "",
    api_key: str = "",
) -> dict:
    from google.genai import types

    q = (question or "").strip()
    if not q:
        raise ValueError("Type a question or click one of the quick buttons.")

    page_text = (ocr_text or "").strip() or _extract_page_text(pdf_bytes, page_num)
    sys_msg = (
        "You are a helpful PDF document assistant embedded in SnapPDF. "
        "Answer clearly and concisely using plain text or short bullets based strictly on the document page."
    )

    # If the page has enough selectable text, send text; otherwise send the rendered page image directly to Vision!
    if len(page_text) >= 60:
        contents = f"Document Page {page_num + 1} text:\n\"\"\"\n{page_text[:12000]}\n\"\"\"\n\nUser request: {q}"
        used_vision = False
    else:
        png_bytes = _pdf_page_to_png_bytes(pdf_bytes, page_num, dpi=180)
        contents = [
            types.Part.from_bytes(data=png_bytes, mime_type="image/png"),
            f"Read this document page carefully and answer the user's request:\n{q}",
        ]
        used_vision = True

    answer, model_used = _call_gemini(contents, api_key=api_key, system_instruction=sys_msg, temperature=0.25)
    return {"answer": answer, "model": model_used, "used_vision": used_vision}


def read_handwriting_ai(
    image_bytes: bytes = None,
    pdf_bytes: bytes = None,
    page_num: int = 0,
    mode: str = "clean",
    language_hint: str = "Auto",
    api_key: str = "",
) -> dict:
    from google.genai import types

    if image_bytes:
        png_bytes = _normalize_image_to_png(image_bytes)
    elif pdf_bytes:
        png_bytes = _pdf_page_to_png_bytes(pdf_bytes, page_num, dpi=220)
    else:
        raise ValueError("Upload a handwritten photo or open a PDF page first.")

    mode_rules = {
        "clean": (
            "Transcribe ALL handwritten and printed text accurately line by line. "
            "Preserve headings, numbered lists, and math formulas cleanly. "
            "If a single word is genuinely illegible, write [illegible] instead of guessing wildly."
        ),
        "notes": (
            "Read the handwriting and convert it into neat, well-organized study/meeting notes "
            "with clear headings and concise bullet points. Fix obvious spelling slips."
        ),
        "translate": (
            "Read all handwritten text in any language on this page and output a clean, natural English translation."
        ),
    }
    lang_note = "" if (not language_hint or language_hint == "Auto") else f" Expected language/script: {language_hint}."
    prompt = mode_rules.get(mode, mode_rules["clean"]) + lang_note + "\nOutput only the transcribed text—no intro or outro."

    sys_msg = (
        "You are an expert OCR and handwriting transcription engine. "
        "Read cursive, block handwriting, margin notes, equations, tables, and multi-script notes (English, Hindi, Bengali, etc.) accurately."
    )

    contents = [
        types.Part.from_bytes(data=png_bytes, mime_type="image/png"),
        prompt,
    ]
    text, model_used = _call_gemini(contents, api_key=api_key, system_instruction=sys_msg, temperature=0.1)
    return {"text": text, "model": model_used}