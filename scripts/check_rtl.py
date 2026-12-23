#!/usr/bin/env python3
"""check_rtl.py — static linter for Arabic / RTL document defects.

Usage:
    python3 scripts/check_rtl.py document.md
    python3 scripts/check_rtl.py page.html --strict

Exit code 0 = clean (warnings allowed unless --strict),
1 = at least one error (or any warning with --strict).

Standard library only.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
LATIN_PUNCT = re.compile(r"[,;?]")
FENCE = re.compile(r"^\s*(```|~~~)")
# Separators that live *inside* a number: the comma of 1,234.56 and the decimal
# point. They are not Latin punctuation in the prose sense, so they are removed
# before the punctuation check (see strip_noise). A comma or full stop that
# merely follows a digit ("سعر 5, ثم") is not matched, because the lookahead
# requires another digit right after it.
NUMBER_SEPARATOR = re.compile(r"(?<=\d)[.,](?=\d)")
NUMBER_PERCENT = re.compile(r"(?<=\d)\s?%")
INLINE_CODE = re.compile(r"`[^`]*`")
HTML_TAG = re.compile(r"<[^>]+>")
# Latin runs the author deliberately isolated are Latin by design: their
# punctuation (a URL query string, "use, then") must not be reported.
ISOLATED_RUN = re.compile(
    r"""(?is)<(span|bdi)\b[^>]*\bdir\s*=\s*["']?(?:ltr|auto)["']?[^>]*>.*?</\1>"""
)
URL = re.compile(r"""(?i)\b(?:https?://|www\.)[^\s<>"')]+""")


def strip_noise(line: str) -> str:
    line = INLINE_CODE.sub(" ", line)
    line = ISOLATED_RUN.sub(" ", line)
    line = URL.sub(" ", line)
    line = HTML_TAG.sub(" ", line)
    # 1,234.56 and 95% are numbers, not punctuation: drop the separators and the
    # percent sign that sit between/behind digits before looking for Latin marks.
    line = NUMBER_SEPARATOR.sub("", line)
    line = NUMBER_PERCENT.sub("", line)
    return line


def check_line(line: str, no: int, report) -> None:
    raw = line.rstrip("\n")
    probe = strip_noise(raw)
    if not ARABIC.search(probe):
        return

    # Latin punctuation inside Arabic runs — usually a copy/paste artefact.
    if LATIN_PUNCT.search(probe):
        report("error", no, "Latin punctuation (, ; ?) inside Arabic text — use ، ؛ ؟")

    if probe.count("(") != probe.count(")"):
        report("error", no, "unbalanced parentheses")

    if LATIN_WORD.search(probe):
        isolated = 'dir="ltr"' in raw or 'dir="auto"' in raw or "unicode-bidi" in raw
        if not isolated:
            report(
                "warning",
                no,
                "Latin word inside Arabic text without <span dir=\"ltr\"> — punctuation "
                "may jump to the wrong end",
            )

    if "\ufffd" in raw:
        report("error", no, "replacement character U+FFFD found — encoding damage")

    if "??" in probe or "؟؟" in probe:
        report("warning", no, "double question mark — intended?")


def check_html(text: str, report) -> None:
    m = re.search(r"<html[^>]*>", text, re.I)
    if m:
        tag = m.group(0)
        if 'dir="rtl"' not in tag and "dir='rtl'" not in tag:
            report("error", 1, '<html> tag is missing dir="rtl"')
        if not re.search(r'lang="(ar|fa|ur|ku|ps)"', tag):
            report("warning", 1, '<html> has no lang="ar" / fa / ur attribute')
    else:
        report("warning", 1, "no <html> tag found — direction will not be set at the root")

    if re.search(r"<table", text, re.I) and "direction: rtl" not in text.replace(" ", " "):
        report("warning", 1, "tables without direction: rtl may render columns in reverse order")


def check_file(path: Path) -> tuple[int, int]:
    text = path.read_text(encoding="utf-8", errors="replace")
    errors = 0
    warnings = 0

    def report(level: str, line: int, msg: str) -> None:
        nonlocal errors, warnings
        if level == "error":
            errors += 1
        else:
            warnings += 1
        print(f"{path}:{line}: [{level}] {msg}")

    if path.suffix.lower() in (".html", ".htm"):
        check_html(text, report)

    in_fence = False
    for i, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        check_line(line, i, report)

    return errors, warnings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Lint Arabic/RTL documents for common defects.")
    ap.add_argument("files", nargs="+", help="files to check (.md, .html, .txt)")
    ap.add_argument("--strict", action="store_true", help="treat warnings as failures")
    args = ap.parse_args(argv)

    total_e = total_w = 0
    for f in args.files:
        p = Path(f)
        if not p.is_file():
            print(f"ERROR: not found: {p}", file=sys.stderr)
            return 2
        e, w = check_file(p)
        total_e += e
        total_w += w

    print(f"--- {total_e} error(s), {total_w} warning(s) ---")
    if total_e or (args.strict and total_w):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
