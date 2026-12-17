# -*- coding: utf-8 -*-
import io
import os
import shutil
import subprocess
import tempfile
import time

try:
    from urllib import pathname2url as _path_to_url  # IronPython 2.7
except ImportError:
    from urllib.request import pathname2url as _path_to_url

try:
    unicode
except NameError:
    unicode = str  # CPython 3 compat

_BROWSER_CANDIDATES = (
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
)


def _candidates():
    found = list(_BROWSER_CANDIDATES)
    local = os.environ.get('LOCALAPPDATA')
    if local:
        found.append(os.path.join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    return found
_TIMEOUT_S = 30.0


def html_path_for(pdf_path):
    return pdf_path[:-4] + u'.html' if pdf_path.lower().endswith('.pdf') else pdf_path + u'.html'


def _print_with(browser, html_path, pdf_path, timeout_s):
    profile = tempfile.mkdtemp(prefix='nosa_pdf_')
    try:
        if os.path.exists(pdf_path):
            os.remove(pdf_path)  # an old file must not count as this run's result
        url = 'file:' + _path_to_url(os.path.abspath(html_path))
        proc = subprocess.Popen([
            browser, '--headless', '--disable-gpu', '--user-data-dir=' + profile,
            '--print-to-pdf=' + pdf_path, url])
        deadline = time.time() + timeout_s
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.2)
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        return os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0
    finally:
        shutil.rmtree(profile, True)


def html_to_pdf(html, pdf_path, browsers=None, print_fn=None, timeout_s=_TIMEOUT_S):
    """Write html next to pdf_path and print it to PDF with Chrome or Edge (headless).

    Returns (pdf_path, True) when the PDF exists, else (html_path, False): the HTML is kept for the user.
    A target that does not end in .pdf is just written as HTML.
    """
    from nosa_utils.telemetry import log_swallowed
    html_path = html_path_for(pdf_path)
    with io.open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    if not pdf_path.lower().endswith('.pdf'):
        return html_path, False
    print_fn = print_fn or _print_with
    for browser in (browsers if browsers is not None else _candidates()):
        if not os.path.exists(browser):
            continue
        try:
            if print_fn(browser, html_path, pdf_path, timeout_s):
                try:
                    os.remove(html_path)
                except OSError:
                    log_swallowed(u'nosa_utils.html_pdf', u'remove_html')
                return pdf_path, True
        except Exception:
            log_swallowed(u'nosa_utils.html_pdf', u'html_to_pdf')
    return html_path, False
