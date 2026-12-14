# -*- coding: utf-8 -*-
import io
import os
import shutil
import sys
import tempfile
import unittest

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import html_pdf  # noqa: E402


class HtmlPdfTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.pdf = os.path.join(self.dir, u'report.pdf')
        self.exe = os.path.join(self.dir, u'fake.exe')
        io.open(self.exe, 'w').close()

    def tearDown(self):
        shutil.rmtree(self.dir, True)

    def test_html_path(self):
        self.assertEqual(html_pdf.html_path_for(u'a/b.PDF'), u'a/b.html')
        self.assertEqual(html_pdf.html_path_for(u'a/b'), u'a/b.html')

    def test_pdf_when_browser_prints(self):
        def fake(browser, html, pdf, timeout):
            io.open(pdf, 'wb').write(b'%PDF')
            return True
        path, ok = html_pdf.html_to_pdf(u'<p>\u00f1</p>', self.pdf, [self.exe], fake)
        self.assertTrue(ok)
        self.assertEqual(path, self.pdf)

    def test_falls_back_to_html_without_browser(self):
        path, ok = html_pdf.html_to_pdf(u'<p>x</p>', self.pdf, [os.path.join(self.dir, 'none.exe')])
        self.assertFalse(ok)
        self.assertTrue(path.endswith(u'.html') and os.path.exists(path))

    def test_next_browser_tried_after_failure(self):
        calls = []
        def fake(browser, html, pdf, timeout):
            calls.append(browser)
            if len(calls) == 1:
                raise OSError('boom')
            return True
        second = os.path.join(self.dir, u'second.exe')
        io.open(second, 'w').close()
        path, ok = html_pdf.html_to_pdf(u'x', self.pdf, [self.exe, second], fake)
        self.assertTrue(ok)
        self.assertEqual(calls, [self.exe, second])

    def test_html_target_is_not_printed(self):
        called = []
        html_target = os.path.join(self.dir, u'report.html')
        path, ok = html_pdf.html_to_pdf(u'x', html_target, [self.exe], lambda *a: called.append(a) or True)
        self.assertFalse(ok)
        self.assertFalse(called)
        self.assertTrue(path.endswith(u'.html'))
        self.assertTrue(os.path.exists(path))

    def test_html_removed_after_pdf(self):
        def fake(browser, html, pdf, timeout):
            io.open(pdf, 'wb').write(b'%PDF')
            return True
        html_pdf.html_to_pdf(u'x', self.pdf, [self.exe], fake)
        self.assertFalse(os.path.exists(html_pdf.html_path_for(self.pdf)))


if __name__ == '__main__':
    unittest.main()
