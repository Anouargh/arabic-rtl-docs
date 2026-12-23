#!/usr/bin/env python3
"""Tests for scripts/rtl_pdf.py — engine order, bidi repairs, post-render check."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rtl_pdf  # noqa: E402


class EngineOrder(unittest.TestCase):
    """Chromium must be tried before wkhtmltopdf: wkhtmltopdf breaks Arabic."""

    def setUp(self):
        self._which = rtl_pdf.which
        self._module = rtl_pdf.have_weasyprint_module

    def tearDown(self):
        rtl_pdf.which = self._which
        rtl_pdf.have_weasyprint_module = self._module

    def fake(self, present):
        rtl_pdf.which = lambda name: f"/usr/bin/{name}" if name in present else None
        rtl_pdf.have_weasyprint_module = lambda: "weasyprint" in present

    def test_weasyprint_first(self):
        self.fake({"weasyprint", "wkhtmltopdf", "google-chrome"})
        self.assertEqual(rtl_pdf.detect_engine("auto"), "weasyprint")

    def test_chromium_beats_wkhtmltopdf(self):
        self.fake({"wkhtmltopdf", "google-chrome"})
        self.assertEqual(rtl_pdf.detect_engine("auto"), "google-chrome")

    def test_chromium_binary_name(self):
        self.fake({"wkhtmltopdf", "chromium"})
        self.assertEqual(rtl_pdf.detect_engine("auto"), "chromium")

    def test_wkhtmltopdf_only_as_last_resort(self):
        self.fake({"wkhtmltopdf"})
        self.assertEqual(rtl_pdf.detect_engine("auto"), "wkhtmltopdf")

    def test_no_engine(self):
        self.fake(set())
        self.assertIsNone(rtl_pdf.detect_engine("auto"))

    def test_forced_engine_missing_dies(self):
        self.fake(set())
        with self.assertRaises(SystemExit):
            rtl_pdf.detect_engine("wkhtmltopdf")


class BidiRepairs(unittest.TestCase):
    def test_iso_date_is_isolated(self):
        html = "<p>التاريخ هو 2026-12-23 هنا.</p>"
        out = rtl_pdf.protect_rtl_tokens(html)
        self.assertIn('<span dir="ltr">2026-12-23</span>', out)

    def test_date_inside_code_is_untouched(self):
        html = "<p>نص <code>2026-12-23</code> نص.</p>"
        self.assertEqual(rtl_pdf.protect_rtl_tokens(html), html)

    def test_date_inside_pre_is_untouched(self):
        html = "<pre>2026-12-23</pre>"
        self.assertEqual(rtl_pdf.protect_rtl_tokens(html), html)

    def test_date_already_isolated_is_untouched(self):
        html = '<p>التاريخ <span dir="ltr">2026-12-23</span> هنا.</p>'
        self.assertEqual(rtl_pdf.protect_rtl_tokens(html), html)

    def test_non_date_numbers_untouched(self):
        html = "<p>المبلغ 1,234.56 والنسبة 95%.</p>"
        self.assertEqual(rtl_pdf.protect_rtl_tokens(html), html)

    def test_straight_quotes_around_arabic(self):
        html = '<p>قال: "هذا العمل جيد" ثم غادر.</p>'
        out = rtl_pdf.protect_rtl_tokens(html)
        self.assertIn("\u201cهذا العمل جيد\u201d", out)

    def test_straight_quotes_around_latin_untouched(self):
        html = '<p>قال: "hello world" ثم غادر.</p>'
        self.assertEqual(rtl_pdf.protect_rtl_tokens(html), html)

    def test_date_after_closed_isolated_spans(self):
        # Regression: a closing </span> used to leave the walker in "skip"
        # mode forever, so every later date in the document stayed unisolated.
        html = ('<p>أ <span dir="ltr">A</span> ب <span dir="ltr">B</span> '
                'التاريخ 2026-12-23 هنا.</p>')
        out = rtl_pdf.protect_rtl_tokens(html)
        self.assertIn('<span dir="ltr">2026-12-23</span>', out)


class PostRenderCheck(unittest.TestCase):
    def test_missing_file_fails(self):
        with self.assertRaises(SystemExit) as ctx:
            rtl_pdf.verify_pdf(Path("/tmp/does-not-exist-xyz.pdf"), "نص عربي", "weasyprint")
        self.assertEqual(ctx.exception.code, 3)

    def test_tiny_file_fails(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".pdf", delete=False) as fh:
            fh.write(b"%PDF-1.4\n")
            path = Path(fh.name)
        try:
            with self.assertRaises(SystemExit) as ctx:
                rtl_pdf.verify_pdf(path, "نص عربي", "weasyprint")
            self.assertEqual(ctx.exception.code, 3)
        finally:
            path.unlink()

    def test_non_pdf_fails(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".pdf", delete=False) as fh:
            fh.write(b"<html>" + b"x" * 5000)
            path = Path(fh.name)
        try:
            with self.assertRaises(SystemExit) as ctx:
                rtl_pdf.verify_pdf(path, "نص عربي", "weasyprint")
            self.assertEqual(ctx.exception.code, 3)
        finally:
            path.unlink()

    def test_missing_pdftotext_is_skipped_not_passed(self):
        # Without pdftotext the text checks cannot run: the script must say so
        # and must not report a text check it never performed.
        with tempfile.NamedTemporaryFile("wb", suffix=".pdf", delete=False) as fh:
            fh.write(b"%PDF-1.4\n" + b"0" * 4000)
            path = Path(fh.name)
        real_which = rtl_pdf.which
        rtl_pdf.which = lambda name: None if name == "pdftotext" else real_which(name)
        try:
            import contextlib, io
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rtl_pdf.verify_pdf(path, "نص عربي", "google-chrome")
            self.assertIn("SKIPPED the text checks", err.getvalue())
        finally:
            rtl_pdf.which = real_which
            path.unlink()


class ArabicShare(unittest.TestCase):
    def test_share(self):
        self.assertGreater(rtl_pdf.arabic_share("نص عربي"), 0.9)
        self.assertEqual(rtl_pdf.arabic_share("latin only"), 0.0)
        self.assertEqual(rtl_pdf.arabic_share("   "), 0.0)


if __name__ == "__main__":
    unittest.main()
