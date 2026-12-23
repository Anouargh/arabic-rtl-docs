---
name: arabic-rtl-docs
description: Typeset Arabic, Persian and Urdu (right-to-left) documents correctly — Markdown/HTML/DOCX to print-ready PDF with proper shaping, direction, bidi-safe numbers, mirrored punctuation and page furniture. Use whenever a document contains Arabic script, when a user asks for an Arabic PDF or report, or when text renders reversed, disconnected, left-aligned or with broken brackets.
license: MIT
---

# Arabic / RTL Document Typesetting

Most "just export to PDF" tooling silently breaks Arabic text: letters come out
disconnected, lines read left-to-right, brackets flip, numbers jump to the wrong
end of the sentence, and page numbers sit on the wrong side. This skill fixes
that with one repeatable pipeline instead of hand-tweaking every export.

## When to use

Trigger this skill when **any** of these is true:

- The document contains Arabic script (Arabic, Darija, Persian, Urdu, Pashto, Kurdish).
- The user asks for an "Arabic PDF", "RTL report", "document in Arabic".
- The user reports: text is reversed, letters are disconnected, punctuation
  jumps, `()` or `""` look wrong, page numbers on the wrong side, tables read
  left-to-right.
- You are about to convert Markdown / HTML / DOCX into a PDF that contains
  Arabic content.

Do **not** use it for plain Latin-only documents.

## The four rules that actually matter

1. **Direction is set once, at the root.** The HTML root must carry
   `dir="rtl"` and `lang="ar"`. Never rely on the renderer's auto-detection.
2. **Never hardcode the font.** Bundled `Noto Naskh Arabic` comes with this
   skill (`assets/fonts/`). Falling back to a Latin font is the #1 cause of
   "tofu boxes" and unshaped letters.
3. **Latin content inside Arabic text needs isolation.** Wrap Latin words,
   code and URLs in `<span dir="ltr">…</span>` (or `unicode-bidi: isolate`),
   otherwise the bidi algorithm drags the surrounding full stop and brackets
   to the wrong end of the line.
4. **Numbers are fine — digits stay Western unless the user asks for
   Arabic-Indic.** Do not "fix" numbers by hand; let the bidi algorithm do it.
   Only isolate a number when it directly touches punctuation, e.g. a percent
   sign or a dash.

## Workflow

### 1. Inspect the source

```bash
python3 scripts/check_rtl.py path/to/document.md
```

`check_rtl.py` is a static linter. It reports, per line: Latin punctuation
inside Arabic runs, mismatched brackets, un-isolated Latin/URL tokens, missing
`dir` attributes in HTML, and paragraphs mixing scripts without isolation.
**Fix every `error` before rendering.** `warning` items are stylistic.

### 2. Convert to RTL HTML with Pandoc

Markdown (gfm) and DOCX are both supported:

```bash
pandoc input.md -f gfm -t html5 -s \
  --metadata title="عنوان التقرير" \
  -o /tmp/doc.html
```

For DOCX: `pandoc input.docx -t html5 -s -o /tmp/doc.html`.
Pandoc preserves the paragraph order; the CSS handles direction.

If the source is plain text, wrap it first: every line becomes a `<p>`.

### 3. Render to PDF

```bash
python3 scripts/rtl_pdf.py input.md -o output.pdf --title "عنوان التقرير"
```

The script does steps 2 and 3 for you:
- picks the first available PDF engine (`weasyprint` → `chromium`/`google-chrome` →
  `wkhtmltopdf`, which is last because it breaks Arabic),
- isolates ISO dates and typographic-quotes straight quotes around Arabic,
- injects `assets/rtl.css`,
- registers the bundled Arabic font through `@font-face` when a font directory
  is available,
- verifies the PDF it just wrote (see step 4) and prints `OK <path>`, or exits 3.

**Engine names in the output:** `engine=google-chrome` or `engine=chromium` is the
best result. `engine=weasyprint` is good. If the output line says
`engine=wkhtmltopdf`, the PDF is suspect by definition: open it before you ship it,
and if you can, install Chrome and re-render. The script also prints a warning
before rendering in that case.

Useful flags:

| Flag | What it does |
|---|---|
| `--title TEXT` | Sets `<title>` and the running header |
| `--no-page-numbers` | Drops the page number footer |
| `--font-dir DIR` | Overrides the font search path |
| `--keep-html` | Leaves the intermediate HTML next to the PDF for debugging |

### 4. Verify before delivering

The script already gates the render: it checks the file exists, is over 2 KB,
starts with `%PDF-`, yields text through `pdftotext`, that text contains Arabic,
and the Arabic share matches the source. A failure exits with code 3 and names
what to check. Read that output; do not report success over it.

That check cannot see shaping, so still open the PDF once. Check the rendered
text visually:

- first line is right-aligned, ends at the right margin;
- a Latin word inside an Arabic sentence keeps its own punctuation in place;
- parentheses around Arabic text face the right way;
- the page number is at the outer/left edge and is not mirrored;
- no `□ □ □` tofu boxes.

If an engine renders a bad fallback, retry with the next engine in the chain
(`--engine`), don't ship the broken file.

## Hard rules

- **No manual reversing.** The string `"abc"` written backwards in source is
  always a bug, never a fix. Direction is the renderer's job.
- **No Arabic-Indic digit conversion** unless the user explicitly asks.
  Arabic-Indic is `٠١٢٣٤٥٦٧٨٩`; Persian/Urdu uses `۰۱۲۳۴۵۶۷۸۹`. If you
  convert, say which one you used.
- **Keep `lang="ar"` even when a Persian or Urdu document is rendered with
  `dir="rtl"`** — set the correct `lang` code (`ar`, `fa`, `ur`, `ku`, `ps`)
  because font shaping and hyphenation depend on it.
- **Vocalisation (تشكيل) is optional but must be preserved verbatim** if present
  in the source. Never strip diacritics to "clean up" text.
- **Markdown tables in RTL** need `table { direction: rtl }`; without it the
  column order flips and looks right while being backwards. `rtl.css` already
  handles this.
- **Code blocks stay LTR.** `pre, code { direction: ltr; unicode-bidi: embed }`
  is already in the stylesheet; do not remove it.

## Common failure modes (and the fix)

| Symptom | Cause | Fix |
|---|---|---|
| Letters appear disconnected | Renderer used a Latin fallback font | Ensure `@font-face` resolves; check the font actually exists |
| Line reads left-to-right | No `dir="rtl"` on root | Set it; re-render |
| `(` renders as `)` | Brackets auto-mirrored without direction | Set `dir` on the HTML root, not on individual spans |
| Full stop jumps to the left end | Arabic + Latin run without isolation | Wrap the Latin run in `<span dir="ltr">` |
| Numbers reversed (`١٢٣` → `٣٢١`) | A tool reversed the string | Delete the reversal; the bidi algorithm handles it |
| Table columns in reverse order | `direction: rtl` missing on `table` | Add it (already in `rtl.css`) |
| Page numbers on the right side | Left/right margin boxes swapped | CSS `@page` margin boxes follow the root direction; re-render |
| Date reversed (`2026-12-23` → `23-12-2026`) | ISO date not isolated in RTL text | The script isolates ISO dates automatically; if you post-process the HTML yourself, wrap them in `<span dir="ltr">` |
| Overlapping glyphs, colliding Latin runs | Rendered by `wkhtmltopdf` | Re-render with Chrome/Chromium or WeasyPrint; do not ship the wkhtmltopdf file |
| ToFU boxes `□□□` | Font not embedded | Use the bundled font directory |

## Files in this skill

```
SKILL.md                     this file
scripts/rtl_pdf.py           Markdown/HTML → RTL PDF (single command)
scripts/check_rtl.py         static linter for RTL defects
tests/                       unittest suite (python3 -m unittest discover -s tests)
assets/rtl.css               print stylesheet (direction, fonts, tables, code)
assets/fonts/                Noto Naskh Arabic (OFL)
examples/sample.md           a demo document in Arabic
```

## Dependencies

- `pandoc` (required for Markdown/DOCX conversion)
- One PDF engine, best first: `chromium` / `google-chrome`, `weasyprint`, and
  `wkhtmltopdf` only as a last resort (it breaks Arabic shaping and has no
  usable text layer)
- `pdftotext` (poppler-utils) for the post-render text check; without it that
  part is skipped and said so
- `python3` (standard library only — no pip installs)

Install on Debian/Ubuntu:

```bash
sudo apt install pandoc poppler-utils
# best engine: install Google Chrome or Chromium
# server without a browser: pip install weasyprint
```
