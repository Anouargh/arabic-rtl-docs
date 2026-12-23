#!/usr/bin/env python3
"""Tests for scripts/check_rtl.py — run with:  python3 -m unittest discover -s tests

The cases below are the defects that actually bit us, not invented ones:
formatted numbers (1,234.56) used to be reported as Latin punctuation, which
made every Arabic document with a formatted figure fail the lint.
"""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_rtl  # noqa: E402


def lint(text: str, suffix: str = ".md") -> tuple[int, int]:
    """Write text to a temp file, lint it, return (errors, warnings)."""
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as fh:
        fh.write(text)
        path = Path(fh.name)
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            return check_rtl.check_file(path)
    finally:
        path.unlink()


class FormattedNumbers(unittest.TestCase):
    """Numbers are not punctuation: 1,234.56 must lint clean."""

    def test_thousands_separator_and_decimal_point(self):
        errors, warnings = lint("المبلغ الإجمالي هو 1,234.56 درهم.\n")
        self.assertEqual(errors, 0, "1,234.56 must not be read as Latin punctuation")
        self.assertEqual(warnings, 0)

    def test_percent_after_digits(self):
        errors, _ = lint("نسبة النجاح المطلوبة هي 95% على الأقل.\n")
        self.assertEqual(errors, 0)

    def test_number_percent_and_date_on_one_line(self):
        errors, _ = lint("الأرقام: 1,234.56 و 7% و 2026-12-23 في نفس السطر.\n")
        self.assertEqual(errors, 0)

    def test_number_inside_parentheses(self):
        errors, _ = lint("المجموع (1,234.56) درهم.\n")
        self.assertEqual(errors, 0)

    def test_plain_decimal(self):
        errors, _ = lint("المعدل 0.5 فقط.\n")
        self.assertEqual(errors, 0)

    def test_real_latin_comma_still_flagged(self):
        # A comma that follows a digit but is followed by a space is prose
        # punctuation, not a thousands separator, and must still be reported.
        errors, _ = lint("ذهب إلى السوق, ثم عاد.\n")
        self.assertEqual(errors, 1)

    def test_latin_semicolon_still_flagged(self):
        errors, _ = lint("ذهب إلى السوق; ثم عاد.\n")
        self.assertEqual(errors, 1)

    def test_latin_question_mark_still_flagged(self):
        errors, _ = lint("هل هذا صحيح?\n")
        self.assertEqual(errors, 1)

    def test_arabic_punctuation_is_clean(self):
        errors, warnings = lint("هل هذا صحيح؟ نعم، هذا صحيح؛ ولا شك.\n")
        self.assertEqual((errors, warnings), (0, 0))

    def test_url_with_query_parameters(self):
        # A URL carries ? and & by design; inside an isolated span it is not
        # a punctuation mistake.
        errors, _ = lint('الرابط <span dir="ltr">https://example.com/s?q=ar&page=2</span> هنا.\n')
        self.assertEqual(errors, 0)

    def test_bare_url(self):
        errors, _ = lint("الرابط https://example.com/s?q=ar&page=2 هنا.\n")
        self.assertEqual(errors, 0)

    def test_punctuation_after_isolated_run_still_checked(self):
        errors, _ = lint('كلمة <span dir="ltr">README</span> ثم نص, ثم نص.\n')
        self.assertEqual(errors, 1)


class OtherChecks(unittest.TestCase):
    def test_unbalanced_parentheses(self):
        errors, _ = lint("هذا مثال (ناقص.\n")
        self.assertEqual(errors, 1)

    def test_replacement_character(self):
        errors, _ = lint("نص فيه \ufffd عطب.\n")
        self.assertEqual(errors, 1)

    def test_unisolated_latin_word_warns(self):
        errors, warnings = lint("هذا نص فيه word لاتيني.\n")
        self.assertEqual(errors, 0)
        self.assertEqual(warnings, 1)

    def test_isolated_latin_word_is_clean(self):
        errors, warnings = lint('هذا نص فيه <span dir="ltr">word</span> لاتيني.\n')
        self.assertEqual((errors, warnings), (0, 0))

    def test_fenced_code_is_skipped(self):
        errors, _ = lint("```\nx = 1, y = 2;\n```\n")
        self.assertEqual(errors, 0)

    def test_html_without_dir_errors(self):
        errors, _ = lint('<html lang="ar"><body><p>نص</p></body></html>\n', suffix=".html")
        self.assertEqual(errors, 1)

    def test_html_with_dir_is_clean(self):
        errors, _ = lint('<html dir="rtl" lang="ar"><body><p>نص</p></body></html>\n', suffix=".html")
        self.assertEqual(errors, 0)


if __name__ == "__main__":
    unittest.main()
