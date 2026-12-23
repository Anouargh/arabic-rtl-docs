#!/usr/bin/env python3
"""arabic-rtl-docs — render Markdown / HTML / DOCX into a correct RTL PDF.

Usage:
    python3 scripts/rtl_pdf.py input.md -o out.pdf --title "عنوان"
    python3 scripts/rtl_pdf.py report.docx -o report.pdf
    python3 scripts/rtl_pdf.py page.html -o page.pdf --engine wkhtmltopdf

Engines are tried in this order unless --engine is given:

    weasyprint  ->  chromium / google-chrome  ->  wkhtmltopdf (last resort)

wkhtmltopdf is kept only as a last resort: it is known to break Arabic shaping
(overlapping glyphs, colliding Latin runs, mangled tables). When it is the only
engine available the script says so loudly and asks you to check the output.

Every export is verified after rendering (see verify_pdf): the file must exist,
be a sane size, start with %PDF-, contain extractable text, and that text must
contain Arabic characters at a share close to the source document. A failed
check exits with code 3 and says what to look at.

Standard library only. Needs `pandoc` for Markdown/DOCX input, and `pdftotext`
(poppler-utils) for the text half of the post-render check.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CSS_PATH = ROOT / "assets" / "rtl.css"
FONT_DIR = ROOT / "assets" / "fonts"

# Arabic script blocks: Arabic, Arabic Supplement, Arabic Extended-A,
# Arabic Presentation Forms A and B.
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

# Chromium family, best first. Chrome and Chromium both shape Arabic correctly
# and are the recommended engine when WeasyPrint is not installed.
CHROMIUM_CANDIDATES = (
    "chromium",
    "chromium-browser",
    "google-chrome",
    "google-chrome-stable",
    "chrome",
)

# A one-page Arabic PDF is never this small; anything under it is a failed render.
MIN_PDF_BYTES = 2000
# Below this share of Arabic in the source we do not police the output share.
MIN_SOURCE_ARABIC_SHARE = 0.10
# The output must keep at least this fraction of the source's Arabic share.
MIN_ARABIC_SHARE_RATIO = 0.5
MIN_OUTPUT_ARABIC_SHARE = 0.05
# The extracted text must keep at least this share of the source's characters.
MIN_TEXT_KEEP_RATIO = 0.4

WKHTMLTOPDF_WARNING = """\
WARNING: wkhtmltopdf is the only PDF engine on this machine, and it is KNOWN TO
BREAK ARABIC. On the same document it produces overlapping glyphs, colliding
Latin runs and mangled tables, while printing no error.
  The PDF was still written, but you MUST open it and check it by eye.
  Better: install Google Chrome / Chromium (best result), or WeasyPrint, and re-run.
"""


def die(msg: str, code: int = 1) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def which(name: str):
    return shutil.which(name)


def have_weasyprint_module() -> bool:
    """True when the weasyprint Python module can be imported by this interpreter."""
    try:
        r = subprocess.run(
            [sys.executable, "-c", "import weasyprint"],
            capture_output=True,
            timeout=20,
        )
        return r.returncode == 0
    except Exception:
        return False


def detect_engine(preferred: str = "auto"):
    """Pick a PDF engine. Order: weasyprint, then chromium/chrome, then wkhtmltopdf."""
    if preferred != "auto":
        if preferred == "weasyprint":
            if which("weasyprint"):
                return "weasyprint"
            if have_weasyprint_module():
                return "weasyprint-module"
            die("weasyprint not found (neither the command nor the Python module)")
        if not which(preferred):
            die(f"engine not found: {preferred}")
        return preferred
    if which("weasyprint"):
        return "weasyprint"
    if have_weasyprint_module():
        return "weasyprint-module"
    for name in CHROMIUM_CANDIDATES:
        if which(name):
            return name
    if which("wkhtmltopdf"):
        return "wkhtmltopdf"
    return None


def pandoc_to_html(src: Path, out_html: Path, title: str | None, lang: str) -> None:
    if not which("pandoc"):
        die("pandoc is required for Markdown/DOCX input — install it or pass an .html file")
    ext = src.suffix.lower()
    if ext in (".md", ".markdown"):
        # +smart turns straight quotes into typographic ones, which sit better
        # inside RTL blockquotes than a bare " (see README, known limitations).
        fmt = "gfm+smart"
    elif ext == ".html" or ext == ".htm":
        # pandoc's HTML reader is "html"; "html5" is only an output format.
        fmt = "html"
    elif ext == ".docx":
        fmt = "docx"
    else:
        fmt = "gfm+smart"
    cmd = ["pandoc", str(src), "-f", fmt, "-t", "html5", "-s", "-o", str(out_html)]
    if title:
        # Set only <title> (via metadata) — we inject the heading-free <title> tag
        # ourselves in inject(), and pandoc would otherwise emit a duplicate
        # <h1 class="title"> in the body.
        cmd += ["--metadata", f"pagetitle={title}"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        die(f"pandoc failed: {proc.stderr.strip()[:600]}")


def plain_text_to_html(src: Path, out_html: Path, title: str | None, lang: str) -> None:
    text = src.read_text(encoding="utf-8", errors="replace")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    body = "\n".join(f"<p>{html_escape(p)}</p>" for p in paras)
    t = html_escape(title or src.stem)
    out_html.write_text(
        f'<!DOCTYPE html><html lang="{lang}" dir="rtl"><head><meta charset="utf-8">'
        f"<title>{t}</title></head><body>{body}</body></html>",
        encoding="utf-8",
    )


def html_escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_css(font_dir: Path, page_numbers: bool = True) -> str:
    css = CSS_PATH.read_text(encoding="utf-8")
    if not page_numbers:
        css = re.sub(r"@bottom-center\s*\{[^}]*\}", "", css)

    fonts: dict[str, Path] = {}
    if font_dir and font_dir.is_dir():
        for cand in sorted(font_dir.glob("*.ttf")) + sorted(font_dir.glob("*.otf")):
            fonts[cand.name] = cand
    arabic = [p for n, p in sorted(fonts.items()) if "naskh" in n.lower() or "arab" in n.lower()]

    def resolve(m):
        name = Path(m.group(1)).name
        target = fonts.get(name) or (arabic[0] if arabic else None)
        if target is None:
            return 'local("Noto Naskh Arabic")'
        return f'url("{target.resolve().as_uri()}")'

    # Every face in the stylesheet points at fonts/<file>; resolve each one, so a
    # regular + bold pair both load instead of only the first.
    css = re.sub(r'url\("fonts/([^"]+)"\)', resolve, css)

    if not fonts:
        # No local font at all — drop the @font-face blocks so the renderer falls
        # back to system Arabic fonts (still better than refusing to render).
        css = re.sub(r"@font-face\s*\{[^}]*\}", "", css)
    return css


def inject(html_path: Path, css: str, lang: str, title: str | None) -> None:
    html = html_path.read_text(encoding="utf-8", errors="replace")

    # Root direction + language — set once, at the root.
    def fix_root(m):
        attrs = m.group(1)
        attrs = re.sub(r'\s+dir="[^"]*"', "", attrs)
        attrs = re.sub(r'\s+lang="[^"]*"', "", attrs)
        return f'<html{attrs} dir="rtl" lang="{lang}">'

    if re.search(r"<html[^>]*>", html, re.I):
        html = re.sub(r"<html([^>]*)>", fix_root, html, count=1, flags=re.I)
    else:
        html = f'<html dir="rtl" lang="{lang}">\n{html}'

    # Title
    if title:
        esc = html_escape(title)
        if re.search(r"<title>.*?</title>", html, re.I | re.S):
            html = re.sub(r"<title>.*?</title>", f"<title>{esc}</title>", html, count=1, flags=re.I | re.S)
        elif "</head>" in html:
            html = html.replace("</head>", f"<title>{esc}</title>\n</head>", 1)

    style_block = f"<style>\n{css}\n</style>\n"
    if "</head>" in html:
        html = html.replace("</head>", style_block + "</head>", 1)
    else:
        html = f"<head><meta charset=\"utf-8\">{style_block}</head>" + html

    html_path.write_text(html, encoding="utf-8")


# ---------------------------------------------------------------------------
# Bidi repairs applied to the HTML right before rendering
# ---------------------------------------------------------------------------
# Text that must never be rewritten: code, and runs the author already isolated.
SKIP_TAGS = {"code", "pre", "kbd", "samp", "script", "style", "textarea"}
TAG_SPLIT = re.compile(r"(<[^>]+>)")
# An ISO date inside an Arabic paragraph is reversed by the bidi algorithm:
# after Arabic letters the digits become Arabic numbers, the hyphens stay
# neutral, and the three groups are laid out right-to-left, so 2026-12-23 comes
# out as 23-12-2026. Isolating the date keeps it in the order it was written.
ISO_DATE = re.compile(r"(?<![\w\-])(\d{4}-\d{2}-\d{2})(?![\w\-])")
# Straight quotes around Arabic text, for HTML input where pandoc's +smart
# never runs. Typographic quotes are mirrored by the renderer in RTL, which is
# the conventional Arabic look; a bare " is not.
STRAIGHT_QUOTED_ARABIC = re.compile(r'"([^"<>]{1,300})"')


def walk_text(html: str, transform) -> str:
    """Apply transform() to text nodes only, skipping tags, code and isolated runs."""
    out = []
    stack: list[str] = []  # open tags we must not touch the text of
    for chunk in TAG_SPLIT.split(html):
        if not chunk:
            continue
        if chunk.startswith("<") and chunk.endswith(">"):
            m = re.match(r"<\s*(/)?\s*([a-zA-Z][a-zA-Z0-9]*)", chunk)
            if m:
                closing, name = bool(m.group(1)), m.group(2).lower()
                isolated = name == "span" and re.search(
                    r"""dir\s*=\s*["']?(?:ltr|auto)""", chunk, re.I
                )
                if closing:
                    # Pop back to the matching opener; a stray close is ignored.
                    if name in stack:
                        while stack and stack.pop() != name:
                            pass
                elif (name in SKIP_TAGS or isolated) and not chunk.rstrip().endswith("/>"):
                    stack.append(name)
            out.append(chunk)
        else:
            out.append(chunk if stack else transform(chunk))
    return "".join(out)


def protect_rtl_tokens(html: str) -> str:
    """Isolate ISO dates and give straight quotes around Arabic a typographic pair."""

    def isolate_dates(chunk: str) -> str:
        return ISO_DATE.sub(lambda m: f'<span dir="ltr">{m.group(1)}</span>', chunk)

    def typographic_quotes(chunk: str) -> str:
        def repl(m):
            inner = m.group(1)
            if ARABIC_RE.search(inner):
                return f"\u201c{inner}\u201d"
            return m.group(0)

        return STRAIGHT_QUOTED_ARABIC.sub(repl, chunk)

    return walk_text(walk_text(html, isolate_dates), typographic_quotes)


def render(engine: str, html_path: Path, out_pdf: Path, no_numbers: bool) -> None:
    if engine == "weasyprint-module":
        cmd = [sys.executable, "-m", "weasyprint", "-q", str(html_path), str(out_pdf)]
    elif engine == "weasyprint":
        cmd = ["weasyprint", str(html_path), str(out_pdf)]
    elif engine == "wkhtmltopdf":
        cmd = ["wkhtmltopdf", "--enable-local-file-access", "-q", "--encoding", "utf-8"]
        if no_numbers:
            cmd += ["--footer-center", " "]
        else:
            cmd += ["--footer-center", "[page]", "--footer-font-size", "9"]
        cmd += [str(html_path), str(out_pdf)]
    else:
        # chromium family
        cmd = [
            engine,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            html_path.resolve().as_uri(),
        ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        die(f"engine {engine} failed (exit {proc.returncode}): {detail[-600:]}")


def html_to_text(html: str) -> str:
    """Rough text of the rendered document, used as the reference for verification."""
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<!--.*?-->", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = (
        html.replace("&nbsp;", " ")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&amp;", "&")
    )
    return re.sub(r"[ \t\r\n]+", " ", html).strip()


def arabic_share(text: str) -> float:
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0.0
    return sum(1 for c in chars if ARABIC_RE.match(c)) / len(chars)


def verify_pdf(pdf_path: Path, source_text: str, engine: str) -> None:
    """Post-render check. Raises SystemExit(3) with instructions if the PDF is suspect."""
    problems: list[str] = []

    if not pdf_path.is_file():
        die(f"verification failed: no file at {pdf_path} (engine={engine})", 3)
    size = pdf_path.stat().st_size
    if size < MIN_PDF_BYTES:
        problems.append(
            f"file is only {size} bytes (under the {MIN_PDF_BYTES}-byte floor): the render "
            "produced little or nothing"
        )
    with pdf_path.open("rb") as fh:
        head = fh.read(5)
    if head != b"%PDF-":
        problems.append("file does not start with %PDF-: it is not a PDF at all")

    if not which("pdftotext"):
        print(
            "[verify] pdftotext not found — SKIPPED the text checks. The PDF was not "
            "proven to contain readable Arabic; install poppler-utils and re-run.",
            file=sys.stderr,
        )
        if problems:
            _report_problems(pdf_path, engine, problems)
        print(f"[verify] size only: {size} bytes (text checks skipped)")
        return

    proc = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", str(pdf_path), "-"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        problems.append(f"pdftotext could not read the file: {proc.stderr.strip()[:300]}")
        text = ""
    else:
        text = proc.stdout

    extracted = re.sub(r"[ \t\r\n]+", " ", text).strip()
    pages = max(1, text.count("\f") if text.count("\f") else 1)
    if not extracted:
        problems.append("pdftotext extracted no text at all: the pages are probably blank or image-only")
    else:
        if not ARABIC_RE.search(extracted):
            problems.append("the extracted text contains no Arabic characters")
        src_share = arabic_share(source_text)
        out_share = arabic_share(extracted)
        if src_share >= MIN_SOURCE_ARABIC_SHARE:
            if out_share < MIN_OUTPUT_ARABIC_SHARE or out_share < MIN_ARABIC_SHARE_RATIO * src_share:
                problems.append(
                    f"only {out_share:.0%} of the extracted text is Arabic, against "
                    f"{src_share:.0%} in the source: text is missing or the encoding is damaged"
                )
        src_len = len(source_text.replace(" ", ""))
        out_len = len(extracted.replace(" ", ""))
        if src_len and out_len < MIN_TEXT_KEEP_RATIO * src_len:
            problems.append(
                f"the PDF carries {out_len} characters against {src_len} in the source "
                f"(under {MIN_TEXT_KEEP_RATIO:.0%}): pages or paragraphs are missing"
            )

    if problems:
        _report_problems(pdf_path, engine, problems)

    print(
        f"[verify] ok: {pages} page(s), {size} bytes, {len(extracted)} chars extracted, "
        f"Arabic {arabic_share(extracted):.0%} (source {arabic_share(source_text):.0%})"
    )


def _report_problems(pdf_path: Path, engine: str, problems: list[str]) -> None:
    print(f"ERROR: post-render verification failed for {pdf_path} (engine={engine}):", file=sys.stderr)
    for p in problems:
        print(f"  - {p}", file=sys.stderr)
    print("  What to check: open the PDF and look at the Arabic (shaped letters, right-to-left", file=sys.stderr)
    print("  order, table column order, page numbers). If it looks wrong, install Google", file=sys.stderr)
    print("  Chrome / Chromium (best) or WeasyPrint and re-run, or pass --engine.", file=sys.stderr)
    raise SystemExit(3)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render Markdown/HTML/DOCX into a right-to-left PDF.")
    ap.add_argument("input", help="input file (.md, .html, .docx, .txt)")
    ap.add_argument("-o", "--output", help="output PDF path")
    ap.add_argument("--title", help="document title (also used in the HTML head)")
    ap.add_argument("--lang", default="ar", help="language code: ar, fa, ur, ku, ps (default: ar)")
    ap.add_argument(
        "--engine",
        default="auto",
        choices=("auto", "weasyprint", "wkhtmltopdf", "chromium", "chromium-browser",
                 "google-chrome", "google-chrome-stable", "chrome"),
        help="force an engine (default: auto = weasyprint, then chromium/chrome, then wkhtmltopdf)",
    )
    ap.add_argument("--font-dir", help="directory with a .ttf/.otf Arabic font")
    ap.add_argument("--no-page-numbers", action="store_true")
    ap.add_argument("--keep-html", action="store_true", help="keep the intermediate HTML next to the PDF")
    args = ap.parse_args(argv)

    src = Path(args.input)
    if not src.is_file():
        die(f"input not found: {src}")
    out_pdf = Path(args.output) if args.output else src.with_suffix(".pdf")
    engine = detect_engine(args.engine)
    if engine is None:
        die(
            "no PDF engine found. Install Google Chrome / Chromium (best Arabic output), "
            "or: pip install weasyprint"
        )
    if engine == "wkhtmltopdf":
        print(WKHTMLTOPDF_WARNING, file=sys.stderr)

    font_dir = Path(args.font_dir) if args.font_dir else FONT_DIR
    css = build_css(font_dir, not args.no_page_numbers)

    tmpdir = Path(tempfile.mkdtemp(prefix="rtlpdf-"))
    html_path = tmpdir / "document.html"
    ext = src.suffix.lower()

    try:
        if ext in (".md", ".markdown", ".docx", ".html", ".htm"):
            pandoc_to_html(src, html_path, args.title, args.lang)
        elif ext in (".txt",):
            plain_text_to_html(src, html_path, args.title, args.lang)
        else:
            die(f"unsupported input type: {ext} (use .md, .html, .docx or .txt)")
    except SystemExit:
        raise

    inject(html_path, css, args.lang, args.title)
    html_path.write_text(
        protect_rtl_tokens(html_path.read_text(encoding="utf-8", errors="replace")),
        encoding="utf-8",
    )
    render(engine, html_path, out_pdf, args.no_page_numbers)

    if not out_pdf.exists() or out_pdf.stat().st_size == 0:
        die(f"render failed ({engine}) — no output produced. Try another engine with --engine")

    if args.keep_html:
        kept = out_pdf.with_suffix(".html")
        shutil.copy2(html_path, kept)
        print(f"HTML: {kept}")

    # Every export is checked before we call it done.
    verify_pdf(out_pdf, html_to_text(html_path.read_text(encoding="utf-8", errors="replace")), engine)

    quality = "  (LOW QUALITY ENGINE - check by eye)" if engine == "wkhtmltopdf" else ""
    print(f"OK {out_pdf}  ({out_pdf.stat().st_size} bytes, engine={engine}){quality}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
