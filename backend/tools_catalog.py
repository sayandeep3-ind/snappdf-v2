# ==============================================================================
# CENTRAL BRAND CONFIG — Edit ONLY this block to rebrand the entire website!
# ==============================================================================
BRAND = {
    "name": "SnapPDF",
    "accent_part": "PDF",
    "tagline": "We help with your PDF tasks",
    "subtitle": "Fast, private, AI-ready PDF tools — edit normal & curved scanned PDFs, merge, compress, crop, watermark, and convert online.",
    "primary_color": "#16a34a",
    "accent_color": "#2563eb",
    "privacy_note": "Files stay private and are processed in memory — automatically cleared after your session. Free up to 50 MB.",
}

TOP_NAV_SLUGS = [
    "compress-pdf",
    "pdf-editor",
    "sign-pdf",
    "merge-pdf",
    "delete-pdf-pages",
    "crop-pdf",
]

TOOLS_LIST = [
    # --- Edit & Sign ---
    {
        "slug": "pdf-editor", "name": "PDF Editor", "icon": "✏️", "category": "Edit & Sign",
        "popular": True, "ready": True, "editor_route": True, "kind": "editor",
        "short": "Edit text, flatten curved scans, rotate 360°, resize & sign PDFs",
        "cta": "Open Full PDF Editor",
        "steps": [
            "Upload any normal PDF, curved book scan, or phone photo.",
            "Click any text to edit in-place, drag corners to resize, or drag ↻ to rotate 360°.",
            "For scanned pages, click Run AI OCR with Auto-Flatten & Fix Shadows checked, then Apply & Download.",
        ],
    },
    {
        "slug": "sign-pdf", "name": "Fill & Sign", "icon": "✍️", "category": "Edit & Sign",
        "popular": True, "ready": True, "editor_route": True, "kind": "editor",
        "short": "Draw, type, or upload a signature and place stamps on any PDF",
        "cta": "Open Fill & Sign",
        "steps": [
            "Upload your PDF contract, form, or agreement.",
            "Click Sign in the top toolbar to draw, type, or upload a transparent signature.",
            "Place, resize, rotate if needed, and click Apply & Download.",
        ],
    },
    {
        "slug": "delete-pdf-pages", "name": "Delete Pages", "icon": "🗑️", "category": "Edit & Sign",
        "popular": True, "ready": True, "kind": "delete",
        "short": "Visually preview pages and remove unwanted ones from a PDF",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF to view visual thumbnails of every page.",
            "Click any page you want to remove (it turns red with a Delete badge).",
            "Click Delete Marked Pages to download your cleaned PDF.",
        ],
    },
    {
        "slug": "remove-annotations", "name": "Remove Annotations", "icon": "🧹", "category": "Edit & Sign",
        "popular": False, "ready": True, "kind": "remove_annotations",
        "short": "Strip comments, highlights, links, or interactive form fields cleanly",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF document.",
            "Choose which overlays to remove (Comments/Highlights, Links, or Form Fields).",
            "Click Clean PDF to download a clean copy.",
        ],
    },

    # --- Merge ---
    {
        "slug": "merge-pdf", "name": "Merge", "icon": "🔗", "category": "Merge",
        "popular": True, "ready": True, "kind": "merge",
        "short": "Combine multiple PDF files into one single document in any order",
        "cta": "Upload PDF files",
        "steps": [
            "Select 2 or more PDF files from your computer.",
            "Use the up/down arrows to arrange the exact file order.",
            "Click Merge PDF Files to download one combined PDF.",
        ],
    },
    {
        "slug": "organize-pdf", "name": "Organize", "icon": "🗂️", "category": "Merge",
        "popular": False, "ready": True, "kind": "organize",
        "short": "Rearrange, rotate, and delete PDF pages visually",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF to load every page as a visual card.",
            "Move pages left/right, rotate individual pages 90°, or remove unwanted ones.",
            "Click Save Organized PDF to export your updated document.",
        ],
    },
    {
        "slug": "alternate-mix", "name": "Alternate & Mix", "icon": "🔀", "category": "Merge",
        "popular": False, "ready": True, "kind": "alternate_mix",
        "short": "Interleave odd and even scanned pages from two PDFs automatically",
        "cta": "Upload 2 PDF files (Odd & Even)",
        "steps": [
            "Upload File 1 (Odd pages) and File 2 (Even pages).",
            "Check Reverse File 2 if the back sides were scanned in reverse stack order.",
            "Click Mix Odd & Even PDFs to interleave them cleanly.",
        ],
    },

    # --- Split ---
    {
        "slug": "extract-pages", "name": "Extract Pages", "icon": "📄", "category": "Split",
        "popular": True, "ready": True, "kind": "extract",
        "short": "Pick specific pages and save them as a brand new PDF",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF to preview all page thumbnails.",
            "Click the exact pages you want to keep (selected pages highlight green).",
            "Click Extract Selected Pages to download your new PDF.",
        ],
    },
    {
        "slug": "split-pdf", "name": "Split by Pages", "icon": "✂️", "category": "Split",
        "popular": True, "ready": True, "kind": "split",
        "short": "Split a PDF into individual pages, fixed chunks, or custom ranges",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your multi-page PDF file.",
            "Choose Every Page, Every N Pages, or enter custom ranges like 1-3, 4-6.",
            "Click Split PDF to download a clean ZIP (or single PDF for one range).",
        ],
    },
    {
        "slug": "split-in-half", "name": "Split in Half", "icon": "📖", "category": "Split",
        "popular": False, "ready": True, "kind": "split_half",
        "short": "Split two-page book spreads down the middle into single pages",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your scanned book spread or wide PDF.",
            "Pick Vertical (Left & Right) or Horizontal (Top & Bottom) cut direction.",
            "Click Split Pages in Half to download clean single pages.",
        ],
    },
    {
        "slug": "split-by-size", "name": "Split by Size", "icon": "⚖️", "category": "Split",
        "popular": False, "ready": True, "kind": "split_size",
        "short": "Automatically break large PDFs into smaller MB chunks for email",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your large PDF file.",
            "Set the maximum target size in MB for each output chunk.",
            "Click Split by Size to download a ZIP of smaller PDFs.",
        ],
    },

    # --- Compress & Scans ---
    {
        "slug": "compress-pdf", "name": "Compress", "icon": "🗜️", "category": "Compress & Scans",
        "popular": True, "ready": True, "kind": "compress",
        "short": "Reduce PDF file size while keeping text sharp and readable",
        "cta": "Upload PDF file",
        "steps": [
            "Upload any large PDF or scanned document.",
            "Pick Light (best quality), Balanced (recommended), or Maximum compression.",
            "Click Compress PDF and view the exact percentage saved.",
        ],
    },
    {
        "slug": "ocr-pdf", "name": "OCR & Flatten Scan", "icon": "🔍", "category": "Compress & Scans",
        "popular": False, "ready": True, "editor_route": True, "kind": "editor",
        "short": "Flatten curved book scans, lift shadows & make scanned PDFs searchable",
        "cta": "Open Scan OCR & Flattener",
        "steps": [
            "Upload a scanned PDF or book photo into the editor.",
            "Keep Auto-Flatten, Fix Shadows, and Deskew checked and click Run AI OCR.",
            "Copy, search, or edit scanned text directly and export a clean PDF.",
        ],
    },
    {
        "slug": "deskew-pdf", "name": "Deskew", "icon": "📐", "category": "Compress & Scans",
        "popular": False, "ready": True, "editor_route": True, "kind": "editor",
        "short": "Straighten tilted scans and flatten curved pages automatically",
        "cta": "Open Deskew & Flatten",
        "steps": [
            "Upload your crooked PDF scan or phone picture.",
            "Click Run AI OCR with Auto-Flatten & Deskew enabled to straighten it.",
            "Click Apply & Download to save the straightened PDF.",
        ],
    },
    {
        "slug": "handwriting-reader", "name": "Handwriting Reader", "icon": "✍️", "category": "Compress & Scans",
        "popular": True, "ready": True, "editor_route": True, "kind": "editor",
        "short": "Transcribe handwritten notes & photos into clean editable text with Gemini Vision",
        "cta": "Open Handwriting Reader",
    },

    # --- Security ---
    {
        "slug": "protect-pdf", "name": "Protect", "icon": "🔒", "category": "Security",
        "popular": False, "ready": True, "kind": "protect",
        "short": "Encrypt your PDF with AES-256 password protection & permissions",
        "cta": "Upload PDF file",
        "steps": [
            "Upload the PDF you want to lock.",
            "Enter an open password and choose whether printing or copying is allowed.",
            "Click Encrypt & Download to save your AES-256 protected PDF.",
        ],
    },
    {
        "slug": "unlock-pdf", "name": "Unlock", "icon": "🔓", "category": "Security",
        "popular": False, "ready": True, "kind": "unlock",
        "short": "Remove password protection from a PDF you have access to",
        "cta": "Upload protected PDF",
        "steps": [
            "Upload your password-protected PDF file.",
            "Type the current document password to verify access.",
            "Click Unlock & Download to save a clean, password-free copy.",
        ],
    },
    {
        "slug": "watermark-pdf", "name": "Watermark", "icon": "💧", "category": "Security",
        "popular": False, "ready": True, "kind": "watermark",
        "short": "Add diagonal, banner, or tiled transparent watermarks across every page",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF document.",
            "Enter your watermark text, choose Single Centered or Tiled (2×3), and adjust angle/opacity.",
            "Click Add Watermark to download.",
        ],
    },
    {
        "slug": "flatten-pdf", "name": "Flatten", "icon": "📋", "category": "Security",
        "popular": False, "ready": True, "kind": "flatten",
        "short": "Lock form fields, annotations, or entire pages permanently",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF with filled forms or annotations.",
            "Pick Forms & Annotations Only (keeps text selectable) or Full Visual Flatten.",
            "Click Flatten PDF to download.",
        ],
    },

    # --- Convert from PDF ---
    {
        "slug": "pdf-to-jpg", "name": "PDF to JPG", "icon": "🖼️", "category": "Convert from PDF",
        "popular": False, "ready": True, "kind": "pdf_to_jpg",
        "short": "Convert every PDF page into crisp high-resolution JPG or PNG images",
        "cta": "Upload PDF file",
        "steps": [
            "Upload any PDF document.",
            "Choose JPG or PNG format and your preferred DPI resolution (150–300 DPI).",
            "Click Convert to Images to download an image or ZIP.",
        ],
    },
    {
        "slug": "pdf-to-word", "name": "PDF to Word", "icon": "📘", "category": "Convert from PDF",
        "popular": True, "ready": True, "kind": "pdf_to_word",
        "short": "Convert PDF documents into editable Microsoft Word (.docx) files",
        "cta": "Upload PDF file",
        "steps": [
            "Upload a digital PDF file.",
            "Click Convert to Word (.docx) (uses pdf2docx).",
            "Download and open your editable Word document.",
        ],
    },
    {
        "slug": "pdf-to-excel", "name": "PDF to Excel", "icon": "📊", "category": "Convert from PDF",
        "popular": False, "ready": True, "kind": "pdf_to_excel",
        "short": "Extract tables from PDFs straight into Excel CSV or .xlsx spreadsheets",
        "cta": "Upload PDF file",
        "steps": [
            "Upload a PDF containing tables or financial data.",
            "Choose Excel-Ready CSV (instant) or Native .xlsx workbook.",
            "Click Extract Tables to download.",
        ],
    },
    {
        "slug": "pdf-to-text", "name": "PDF to Text", "icon": "📝", "category": "Convert from PDF",
        "popular": False, "ready": True, "kind": "pdf_to_text",
        "short": "Extract clean plain text (.txt) with instant browser copy preview",
        "cta": "Upload PDF file",
        "steps": [
            "Upload any PDF with selectable text.",
            "Choose whether to include page dividers.",
            "Click Extract Text (.txt) to download and copy directly on screen.",
        ],
    },

    # --- Convert to PDF ---
    {
        "slug": "jpg-to-pdf", "name": "JPG to PDF", "icon": "📸", "category": "Convert to PDF",
        "popular": False, "ready": True, "kind": "jpg_to_pdf",
        "short": "Combine JPG, PNG, or WEBP photos into a clean multi-page PDF",
        "cta": "Upload image files",
        "steps": [
            "Upload one or more JPG, PNG, or WEBP pictures.",
            "Reorder your photos and pick Fit to Image, A4, or US Letter.",
            "Click Convert Images to PDF to download.",
        ],
    },
    {
        "slug": "word-to-pdf", "name": "Word to PDF", "icon": "📑", "category": "Convert to PDF",
        "popular": False, "ready": False, "kind": "soon",
        "short": "Convert Microsoft Word (.docx) files into crisp PDFs (Cloud Phase 3)",
    },
    {
        "slug": "html-to-pdf", "name": "HTML to PDF", "icon": "🌐", "category": "Convert to PDF",
        "popular": False, "ready": False, "kind": "soon",
        "short": "Save web pages or HTML code cleanly as a PDF (Cloud Phase 3)",
    },

    # --- Other ---
    {
        "slug": "crop-pdf", "name": "Crop", "icon": "🔲", "category": "Other",
        "popular": True, "ready": True, "kind": "crop",
        "short": "Trim white margins or visually crop PDF pages with a live drag box",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF to preview Page 1 with an interactive crop frame.",
            "Drag the blue box or corners to select the area to keep.",
            "Choose All Pages or Page 1 Only, then click Crop PDF.",
        ],
    },
    {
        "slug": "rotate-pdf", "name": "Rotate", "icon": "🔄", "category": "Other",
        "popular": False, "ready": True, "kind": "rotate",
        "short": "Rotate all pages or individual pages 90°, 180°, or 270° permanently",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF to see every page thumbnail.",
            "Rotate all pages at once or click individual page cards.",
            "Click Save Rotated PDF to download.",
        ],
    },
    {
        "slug": "page-numbers", "name": "Page Numbers", "icon": "🔢", "category": "Other",
        "popular": False, "ready": True, "kind": "page_numbers",
        "short": "Add customizable page numbers to headers or footers in one click",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF document.",
            "Pick corner or center position, format (e.g. Page 1 of 10), and starting number.",
            "Click Add Page Numbers to download.",
        ],
    },
    {
        "slug": "header-footer", "name": "Header & Footer", "icon": "🧾", "category": "Other",
        "popular": False, "ready": True, "kind": "header_footer",
        "short": "Stamp titles, dates, page numbers, or Bates numbering across every page",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your PDF document.",
            "Fill in any Header or Footer slot using tokens like {page}, {total}, {date}, or {bates}.",
            "Click Apply Header & Footer to stamp every page.",
        ],
    },
    {
        "slug": "bates-numbering", "name": "Bates Numbering", "icon": "🏷️", "category": "Other",
        "popular": False, "ready": True, "kind": "bates",
        "short": "Stamp sequential legal/document Bates IDs (e.g. DOC-000001) on every page",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your legal or business PDF.",
            "Set your Bates prefix (e.g. CASE-), starting number, and digit count.",
            "Click Apply Bates Numbers to stamp sequentially across all pages.",
        ],
    },
    {
        "slug": "grayscale-pdf", "name": "Grayscale", "icon": "🌗", "category": "Other",
        "popular": False, "ready": True, "kind": "grayscale",
        "short": "Convert colored PDFs to crisp black-and-white for ink-saving printing",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your colored PDF.",
            "Choose Standard (150 DPI) or High (200 DPI) print sharpness.",
            "Click Convert to Grayscale to download.",
        ],
    },
    {
        "slug": "n-up-pdf", "name": "N-Up", "icon": "⊞", "category": "Other",
        "popular": False, "ready": True, "kind": "n_up",
        "short": "Place 2, 4, or 6 pages onto a single printable sheet cleanly",
        "cta": "Upload PDF file",
        "steps": [
            "Upload your multi-page slides, notes, or PDF.",
            "Pick 2-up, 4-up, or 6-up layout plus sheet size (A4 or US Letter).",
            "Click Create N-Up PDF to combine pages onto sheets.",
        ],
    },
    {
        "slug": "resize-pdf", "name": "Resize Pages", "icon": "📏", "category": "Other",
        "popular": False, "ready": True, "kind": "resize",
        "short": "Standardize mixed PDF page sizes to A4, US Letter, Legal, A3, or A5",
        "cta": "Upload PDF file",
        "steps": [
            "Upload a PDF with mixed or oversized page dimensions.",
            "Select your target paper size and optional white margin.",
            "Click Resize All Pages to scale every page cleanly.",
        ],
    },
    {
        "slug": "repair-pdf", "name": "Repair PDF", "icon": "🛠️", "category": "Other",
        "popular": False, "ready": True, "kind": "repair",
        "short": "Rebuild cross-reference tables and scrub corrupted PDF structures",
        "cta": "Upload PDF file",
        "steps": [
            "Upload a sluggish or slightly damaged PDF file.",
            "Click Repair & Rebuild PDF to reconstruct a clean file structure.",
            "Download the repaired PDF.",
        ],
    },
]

CATEGORY_ORDER = [
    "Most Popular",
    "Edit & Sign",
    "Merge",
    "Split",
    "Compress & Scans",
    "Security",
    "Convert from PDF",
    "Convert to PDF",
    "Other",
]

TOOLS_BY_SLUG = {t["slug"]: t for t in TOOLS_LIST}


def get_catalog_payload() -> dict:
    categories = [{"name": "Most Popular", "tools": [t for t in TOOLS_LIST if t.get("popular")]}]
    for cat in CATEGORY_ORDER[1:]:
        items = [t for t in TOOLS_LIST if t["category"] == cat]
        if items:
            categories.append({"name": cat, "tools": items})
    top_nav = [TOOLS_BY_SLUG[s] for s in TOP_NAV_SLUGS if s in TOOLS_BY_SLUG]
    return {"brand": BRAND, "top_nav": top_nav, "categories": categories, "tools": TOOLS_LIST}