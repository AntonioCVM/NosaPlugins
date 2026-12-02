# -*- coding: utf-8 -*-
"""User-facing text shared by the NOSA windows, in one place so it can be translated. Default locale: British English."""

DEFAULT_LOCALE = u'en-GB'

CATALOGUE = {
    u'en-GB': {
        u'window.error.title': u'NOSA — Window Error',
        u'window.init_failed': u'{0} failed to initialise:\n{1}',
        u'window.open_failed': u'{0} error while opening:\n{1}',
        u'window.load_failed': u'{0} — XAML / window load failed:\n{1}',
        u'loading.default': u'Processing...',
        u'result.summary': u'Created: {0}\nSkipped: {1}\nFailed:  {2}',
        u'result.title.done': u'Done',
        u'result.title.errors': u'Done (with errors)',
        u'button.ok': u'OK',
        u'button.cancel': u'Cancel',
        u'button.close': u'Close',
    },
}

_locale = [DEFAULT_LOCALE]


def set_locale(locale):
    """Choose the catalogue; an unknown locale leaves the current one in place."""
    if locale in CATALOGUE:
        _locale[0] = locale


def t(key, *args):
    """The text for key in the current locale (falling back to the default, then to the key), formatted with args."""
    text = CATALOGUE.get(_locale[0], {}).get(key)
    if text is None:
        text = CATALOGUE[DEFAULT_LOCALE].get(key, key)
    return text.format(*args) if args else text
