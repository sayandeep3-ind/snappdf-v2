import os
import re
import time
import urllib.parse
import urllib.request
import urllib.error

BASE_DIR = os.path.dirname(__file__)
FONTS_DIR = os.path.join(BASE_DIR, "fonts")
CLOUD_CACHE_DIR = os.path.join(BASE_DIR, "fonts_cache")
WINDOWS_FONTS_DIR = r"C:\Windows\Fonts"

os.makedirs(FONTS_DIR, exist_ok=True)
os.makedirs(CLOUD_CACHE_DIR, exist_ok=True)

# Metric-compatible (or closest free) Google Fonts for common PDF fonts
METRIC_MATCH_OPTIONS = [
    {"name": "Arimo (≈ Arial / Helvetica)", "family": "Arimo"},
    {"name": "Carlito (≈ Calibri)", "family": "Carlito"},
    {"name": "Tinos (≈ Times New Roman)", "family": "Tinos"},
    {"name": "Caladea (≈ Cambria)", "family": "Caladea"},
    {"name": "Gelasio (≈ Georgia)", "family": "Gelasio"},
    {"name": "Cousine (≈ Courier New)", "family": "Cousine"},
    {"name": "Open Sans (≈ Segoe UI)", "family": "Open Sans"},
]

# Curated popular Google Fonts (no developer API key required)
POPULAR_GOOGLE_FONTS = [
    "Inter",
    "Roboto",
    "Lato",
    "Montserrat",
    "Poppins",
    "Source Sans 3",
    "Nunito",
    "Work Sans",
    "DM Sans",
    "PT Sans",
    "Ubuntu",
    "Fira Sans",
    "Manrope",
    "Noto Sans",
    "Merriweather",
    "Playfair Display",
    "Libre Baskerville",
    "Lora",
    "EB Garamond",
    "PT Serif",
    "Noto Serif",
    "Roboto Slab",
    "Roboto Mono",
    "JetBrains Mono",
    "Source Code Pro",
    "Oswald",
    "Raleway",
]

# PDF original font keyword -> Google Font family
CLOUD_FONT_MAP = {
    "arial": "Arimo",
    "helvetica": "Arimo",
    "helv": "Arimo",
    "liberation sans": "Arimo",
    "arimo": "Arimo",
    "calibri": "Carlito",
    "carlito": "Carlito",
    "times": "Tinos",
    "tiro": "Tinos",
    "liberation serif": "Tinos",
    "tinos": "Tinos",
    "cambria": "Caladea",
    "caladea": "Caladea",
    "georgia": "Gelasio",
    "gelasio": "Gelasio",
    "courier": "Cousine",
    "cour": "Cousine",
    "consolas": "Cousine",
    "consola": "Cousine",
    "liberation mono": "Cousine",
    "cousine": "Cousine",
    "segoe": "Open Sans",
    "verdana": "Open Sans",
    "tahoma": "Open Sans",
    "open sans": "Open Sans",
    "roboto": "Roboto",
    "inter": "Inter",
    "lato": "Lato",
    "montserrat": "Montserrat",
    "poppins": "Poppins",
}

# Offline fallback: Windows system fonts
WINDOWS_FONT_MAP = {
    "arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "helvetica": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "times": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
    "segoe": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "cambria": ("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf"),
    "courier": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
}

# Offline fallback: common Linux font paths (for cloud deployment)
LINUX_FONT_CANDIDATES = {
    "sans": [
        "/usr/share/fonts/truetype/croscore/Arimo-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "sans_bold": [
        "/usr/share/fonts/truetype/croscore/Arimo-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "serif": [
        "/usr/share/fonts/truetype/croscore/Tinos-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    ],
    "serif_bold": [
        "/usr/share/fonts/truetype/croscore/Tinos-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ],
    "mono": [
        "/usr/share/fonts/truetype/croscore/Cousine-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
}

# Cache negative HTTP lookups for 5 minutes so offline/typos don't stall exports
_FAILED_FETCHES = {}
_FAIL_TTL_SECONDS = 300


def _clean_family_name(family: str) -> str:
    cleaned = re.sub(r"\s+", " ", (family or "").strip())
    if not cleaned or len(cleaned) > 60:
        return ""
    if not re.match(r"^[A-Za-z0-9 \-]+$", cleaned):
        return ""
    return cleaned


def _family_slug(family: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", family.lower()).strip("_")


def _variant_code(is_bold: bool, is_italic: bool) -> str:
    if is_bold and is_italic:
        return "bi"
    if is_bold:
        return "b"
    if is_italic:
        return "i"
    return "r"


def _is_valid_font_bytes(data: bytes) -> bool:
    if not data or len(data) < 2000:
        return False
    magic = data[:4]
    return magic in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")


def match_cloud_family(original_font: str) -> str:
    """Maps any PDF font name (e.g. 'BCDEEE+Calibri-Bold') to a cloud Google Font."""
    raw = (original_font or "").lower()
    # Strip subset prefix like "ABCDEE+"
    if "+" in raw:
        raw = raw.split("+", 1)[1]
    for key, gfont in CLOUD_FONT_MAP.items():
        if key in raw:
            return gfont
    return "Arimo"


def _fetch_ttf_url_from_css2(family: str, is_bold: bool, is_italic: bool):
    """
    Queries Google Fonts CSS2 API with a minimal User-Agent so Google returns
    static TrueType (.ttf) URLs suitable for PyMuPDF.
    """
    encoded = urllib.parse.quote_plus(family)
    if is_bold and is_italic:
        queries = [
            f"{encoded}:ital,wght@1,700",
            f"{encoded}:ital,wght@1,400",
            f"{encoded}:wght@700",
            encoded,
        ]
    elif is_bold:
        queries = [f"{encoded}:wght@700", encoded]
    elif is_italic:
        queries = [f"{encoded}:ital,wght@1,400", encoded]
    else:
        queries = [f"{encoded}:wght@400", encoded]

    headers = {"User-Agent": "SnapPDF-FontFetcher/1.0"}

    for q in queries:
        url = f"https://fonts.googleapis.com/css2?family={q}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                css_text = resp.read().decode("utf-8", errors="ignore")
            ttf_urls = re.findall(r"url\((https://[^)]+\.ttf)\)", css_text)
            if ttf_urls:
                return ttf_urls[0]
        except urllib.error.HTTPError:
            continue
        except Exception:
            break
    return None


def fetch_google_font_ttf(family: str, is_bold: bool = False, is_italic: bool = False):
    """Downloads (once) and caches a static .ttf from Google Fonts inside backend/fonts_cache/."""
    clean_family = _clean_family_name(family)
    if not clean_family:
        return None

    slug = _family_slug(clean_family)
    var = _variant_code(is_bold, is_italic)
    cached_path = os.path.join(CLOUD_CACHE_DIR, f"{slug}__{var}.ttf")

    if os.path.exists(cached_path) and os.path.getsize(cached_path) > 2000:
        return cached_path

    fail_key = f"{slug}:{var}"
    last_fail = _FAILED_FETCHES.get(fail_key)
    if last_fail and (time.time() - last_fail) < _FAIL_TTL_SECONDS:
        return None

    ttf_url = _fetch_ttf_url_from_css2(clean_family, is_bold, is_italic)
    if not ttf_url:
        _FAILED_FETCHES[fail_key] = time.time()
        return None

    try:
        req = urllib.request.Request(ttf_url, headers={"User-Agent": "SnapPDF-FontFetcher/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            font_bytes = resp.read()
        if not _is_valid_font_bytes(font_bytes):
            _FAILED_FETCHES[fail_key] = time.time()
            return None

        tmp_path = cached_path + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(font_bytes)
        os.replace(tmp_path, cached_path)

        # Save metadata marker file so added Google Fonts persist in dropdown after restart
        meta_path = os.path.join(CLOUD_CACHE_DIR, f"{slug}.name")
        if not os.path.exists(meta_path):
            with open(meta_path, "w", encoding="utf-8") as mf:
                mf.write(clean_family)

        _FAILED_FETCHES.pop(fail_key, None)
        return cached_path
    except Exception:
        _FAILED_FETCHES[fail_key] = time.time()
        return None


def _resolve_offline_fallback(target: str, is_bold: bool, is_italic: bool):
    """Falls back gracefully to Windows or Linux system fonts when offline."""
    target_l = (target or "arial").lower()
    idx = (1 if is_bold else 0) + (2 if is_italic else 0)

    # 1. Windows system fonts (local dev offline fallback)
    if os.path.isdir(WINDOWS_FONTS_DIR):
        for key, files in WINDOWS_FONT_MAP.items():
            if key in target_l:
                cand = os.path.join(WINDOWS_FONTS_DIR, files[idx])
                if os.path.exists(cand):
                    return cand
        fallback = os.path.join(WINDOWS_FONTS_DIR, WINDOWS_FONT_MAP["arial"][idx])
        if os.path.exists(fallback):
            return fallback

    # 2. Linux system fonts (cloud server offline fallback)
    if any(k in target_l for k in ("courier", "consola", "mono", "cousine")):
        bucket = "mono"
    elif any(k in target_l for k in ("times", "georgia", "cambria", "serif", "tinos", "caladea", "gelasio")):
        bucket = "serif_bold" if is_bold else "serif"
    else:
        bucket = "sans_bold" if is_bold else "sans"

    for path in LINUX_FONT_CANDIDATES.get(bucket, []):
        if os.path.exists(path):
            return path
    return None


def resolve_font_file(requested_font: str, original_font: str, is_bold: bool, is_italic: bool):
    """
    Resolves the best local or cached cloud .ttf/.otf path for PyMuPDF.
    Priority:
      1) custom:<file> inside backend/fonts/
      2) gfont:<Family> downloaded & cached from Google Fonts
      3) auto / classic font key -> metric-compatible Google Font (cloud-consistent!)
      4) Offline Windows/Linux system font fallback
    """
    req = (requested_font or "auto").strip()

    # 1. User's custom uploaded font file
    if req.startswith("custom:"):
        fname = os.path.basename(req.replace("custom:", "", 1))
        custom_path = os.path.join(FONTS_DIR, fname)
        if os.path.exists(custom_path):
            return custom_path

    # 2. Explicit Google Font selection
    if req.startswith("gfont:"):
        family = req.replace("gfont:", "", 1).strip()
        path = fetch_google_font_ttf(family, is_bold, is_italic)
        if path:
            return path
        # Fallback to regular if requested bold/italic wasn't available
        path_reg = fetch_google_font_ttf(family, False, False)
        if path_reg:
            return path_reg
        return _resolve_offline_fallback(family, is_bold, is_italic)

    # 3. Auto or classic keyword -> Smart Metric-Matched Cloud Font
    lookup_name = original_font if req == "auto" else req
    cloud_family = match_cloud_family(lookup_name)
    cloud_path = fetch_google_font_ttf(cloud_family, is_bold, is_italic)
    if cloud_path:
        return cloud_path

    # 4. Offline OS fallback
    return _resolve_offline_fallback(lookup_name, is_bold, is_italic)


def _list_added_cached_families(known_lower: set) -> list:
    added = []
    if not os.path.isdir(CLOUD_CACHE_DIR):
        return added
    for fname in sorted(os.listdir(CLOUD_CACHE_DIR)):
        if fname.endswith(".name"):
            try:
                with open(os.path.join(CLOUD_CACHE_DIR, fname), "r", encoding="utf-8") as f:
                    fam = f.read().strip()
                if fam and fam.lower() not in known_lower:
                    added.append(fam)
                    known_lower.add(fam.lower())
            except Exception:
                continue
    return added


def list_available_fonts() -> dict:
    """Returns grouped font lists for the UI dropdown (cloud + cached + custom)."""
    groups = [
        {
            "label": "Smart Match",
            "options": [
                {"name": "Auto (Smart Metric Match)", "value": "auto", "family": ""},
            ],
        },
        {
            "label": "Metric-Matched Cloud Fonts",
            "options": [
                {
                    "name": opt["name"],
                    "value": f"gfont:{opt['family']}",
                    "family": opt["family"],
                }
                for opt in METRIC_MATCH_OPTIONS
            ],
        },
        {
            "label": "Popular Google Fonts",
            "options": [
                {"name": fam, "value": f"gfont:{fam}", "family": fam}
                for fam in POPULAR_GOOGLE_FONTS
            ],
        },
    ]

    known_lower = {opt["family"].lower() for opt in METRIC_MATCH_OPTIONS} | {
        fam.lower() for fam in POPULAR_GOOGLE_FONTS
    }
    added = _list_added_cached_families(known_lower)
    if added:
        groups.append({
            "label": "Added Google Fonts",
            "options": [
                {"name": f"{fam} (Cloud)", "value": f"gfont:{fam}", "family": fam}
                for fam in added
            ],
        })

    custom_opts = []
    if os.path.isdir(FONTS_DIR):
        for fname in sorted(os.listdir(FONTS_DIR)):
            if fname.lower().endswith((".ttf", ".otf")):
                label = os.path.splitext(fname)[0]
                custom_opts.append({
                    "name": f"{label} (Custom)",
                    "value": f"custom:{fname}",
                    "family": f"SnapCustom_{_family_slug(label)}",
                    "preview_url": f"/api/fonts/custom/{urllib.parse.quote(fname)}",
                })
    if custom_opts:
        groups.append({"label": "Your Custom Fonts", "options": custom_opts})

    flat = [opt for g in groups for opt in g["options"]]
    return {"groups": groups, "fonts": flat}