# arabic-rtl-docs

**English** · [العربية](README.ar.md)

An agent skill that turns Markdown, HTML or DOCX into a correctly typeset Arabic,
Persian or Urdu (RTL) PDF: connected letters, true right-to-left layout, bidi-safe
numbers and dates, mirrored punctuation, tables in the right column order, and real
page numbers.

| Broken: `wkhtmltopdf` | Correct: Google Chrome |
|---|---|
| ![wkhtmltopdf output: overlapping glyphs, Latin words colliding with the Arabic, the whole document squeezed onto one page, no page numbers](docs/images/before-wkhtmltopdf.png) | ![Google Chrome output: connected Arabic letters, right-to-left paragraphs, table in the right column order, page number 1 at the bottom](docs/images/after-google-chrome.png) |

Same document, same page size, same source file. The left render is what a normal
machine produces by default today, and it reports no error while doing it. The right
one is what this skill produces.

Page 2 of the same Chrome render: numbered list with the numbers on the right margin,
a blockquote whose quotation marks sit the right way round, a second table, page
number 2.

![Page 2 of the hard test document: numbered list, blockquote and table, all right to left](docs/images/hard-document-page-2.png)

## The problem

Most "just export to PDF" paths break Arabic silently. Letters come out
disconnected, lines read left to right, a date flips from `2026-12-23` to
`23-12-2026`, table columns reverse, a bracket lands at the wrong end of the line,
and nothing warns you. The file looks finished and is wrong.

This skill gives an agent one repeatable pipeline that gets these right, and a check
that fails when the output is broken instead of reporting success.

## Install

```bash
cp -r arabic-rtl-docs ~/.claude/skills/        # or wherever your agent reads skills
sudo apt install pandoc poppler-utils          # conversion, and the text check
# one PDF engine, best first: Google Chrome or Chromium, or: pip install weasyprint
```

## Use

```bash
python3 scripts/check_rtl.py document.md
python3 scripts/rtl_pdf.py document.md -o document.pdf --title "عنوان التقرير"
```

```
[verify] ok: 3 page(s), 78536 bytes, 2717 chars extracted, Arabic 79% (source 91%)
OK document.pdf  (78536 bytes, engine=google-chrome)
```

The script runs pandoc, injects the stylesheet and the bundled font, isolates ISO
dates, renders with the best engine available, and verifies the PDF before it says
OK. If the check fails it exits 3 and tells you what to look at.

## What it does

- **Engine order that does not lie.** WeasyPrint, then Chromium / Google Chrome,
  then `wkhtmltopdf` last, with a loud warning when it is the only option left,
  because `wkhtmltopdf` breaks Arabic shaping and prints no error while doing it.
- **A render gate.** Every export is checked: the file exists, starts with `%PDF-`,
  yields text through `pdftotext`, that text contains Arabic, and the Arabic share
  matches the source. No proof, no `OK`.
- **A linter that knows a number from punctuation.** `1,234.56`, `95%`, `2026-12-23`
  and URL query strings pass; a Latin comma in Arabic prose does not.
- **Bidi repairs.** ISO dates are isolated so they keep their order, and straight
  quotes around Arabic become typographic quotes that mirror correctly.
- **A font that copies.** The bundled static Noto Naskh Arabic keeps the PDF text
  layer clean, so copy-paste gives `تقرير` and not `تق رير`.
- **Tests.** 38 unit tests over the engine order, the bidi repairs, the gate and the
  linter.

## Engines

| Order | Engine | Arabic quality | Notes |
|---|---|---|---|
| 1 | `weasyprint` | good | full CSS `@page`, clean text layer, no browser needed |
| 2 | `chromium` / `google-chrome` / `chrome` | best | correct shaping on hard documents; page numbers from Chrome 131 |
| 3 | `wkhtmltopdf` | **broken** | last resort only: overlapping glyphs, colliding Latin runs, mangled tables, no usable text layer |

The engine used is printed on every run. Force one with
`--engine weasyprint|chromium|google-chrome|wkhtmltopdf`.

## Usage

```
python3 scripts/rtl_pdf.py <input> [-o out.pdf] [options]

  --title TEXT          document title (for <title> and running header)
  --lang ar|fa|ur|ku|ps language code (default: ar)
  --engine ENGINE       weasyprint | chromium | google-chrome | wkhtmltopdf
  --font-dir DIR        override the Arabic font directory
  --no-page-numbers     drop the page number footer
  --keep-html           keep the intermediate HTML next to the PDF
```

Inputs: `.md` / `.markdown`, `.html`, `.docx`, `.txt`.
Exit codes: `0` success, `1` usage or engine error, `3` post-render check failed.

## Linter

`check_rtl.py` reports, per line: Latin `, ; ?` inside Arabic text (should be `، ؛ ؟`),
unbalanced parentheses, Latin words not isolated with `<span dir="ltr">`, missing
`dir="rtl"` or `lang="ar"` on `<html>`, tables without `direction: rtl`, and
replacement characters (`U+FFFD`). URLs and the contents of `<span dir="ltr">` are
skipped, because their `?` and `&` are Latin by design.

Exit code 1 on errors; `--strict` also fails on warnings.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Honest limits

- **The gate cannot see shaping.** Overlapping glyphs and broken ligatures are
  visible only to a human eye, so open the PDF once before you deliver it.
- **Quote pairs split across HTML tags** (`"نص <em>عربي</em>"`) are not paired by the
  quote repair, because the two halves are in different text nodes. Use typographic
  quotes directly there.
- **`wkhtmltopdf` is never Arabic-safe**, at any setting. It stays in the chain only
  so the tool produces something on a machine with nothing else.
- **The bundled font is deliberately static.** The variable build of the same family
  renders fine but makes Chrome split Arabic words in the text layer. Do not swap it
  back.

## Files

```
SKILL.md                       the skill instructions the agent reads
scripts/rtl_pdf.py             Markdown/HTML/DOCX → RTL PDF, with the render gate
scripts/check_rtl.py           static linter for RTL defects
tests/                         unittest suite for both scripts
assets/rtl.css                 print stylesheet (direction, fonts, tables, code)
assets/fonts/                  static Noto Naskh Arabic, regular + bold (SIL OFL 1.1)
examples/sample.md             short demo document in Arabic
examples/sample.pdf            its render
examples/hard-test.md          the hard test document used for the screenshots
examples/hard-test.pdf         its render, 3 pages
docs/images/                   the before/after screenshots in this README
```


The document in the screenshots is `examples/hard-test.md`: Arabic with Latin words,
a URL with query parameters, code spans, parentheses, a table with Arabic headers, a
numbered list, a blockquote, percentages, `1,234.56` and ISO dates.

## License

MIT. The bundled Noto Naskh Arabic font is under the SIL Open Font License 1.1
(see `assets/fonts/OFL.txt`).
