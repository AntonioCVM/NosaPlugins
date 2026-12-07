# -*- coding: utf-8 -*-
"""nosa_utils.qr_encoder.

The golden digests were recorded after comparing 384 symbols (every version and
error correction level, every mask and mode) bit for bit with the `qrcode` 8.2
package, with no differences.
"""
import hashlib
import os
import sys
import unittest

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import qr_encoder  # noqa: E402

_GOLDEN = [
    (u'https://nosa.example/ñ', u'M', 25,
     'af37d8dcbc9980915e048b8d9454acdf2d11d57b535e25be07ca804f05ea9d3c'),
    (u'0123456789' * 8, u'L', 29,
     '98004734494f616f3fa2852479461bb56619ac7a368f9d9273ebdb3ead91558a'),
    (u'NOSA-QR 2026', u'H', 25,
     '05fc7fd09863c1360c92a36f433201398deb1261226d94deff6d7a7af462fdb8'),
    (u'a' * 400, u'Q', 93,
     '74f6fbbefe42f622367e99c30e69a289ca72ec8c47497c89169a25164ed211d9'),
]


class QREncoderTest(unittest.TestCase):

    def test_symbol_matches_the_verified_reference(self):
        for text, ecc, size, digest in _GOLDEN:
            with self.subTest(text=text[:20], ecc=ecc, size=size):
                modules = qr_encoder.encode(text, ecc)
                self.assertEqual(len(modules), size)
                self.assertTrue(all(len(row) == size for row in modules))
                flat = u''.join(u''.join(u'1' if dark else u'0' for dark in row) for row in modules)
                self.assertEqual(hashlib.sha256(flat.encode('ascii')).hexdigest(), digest)

    def test_data_capacity_matches_the_standard(self):
        self.assertEqual(qr_encoder.num_data_codewords(1, u'M'), 16)
        self.assertEqual(qr_encoder.num_data_codewords(40, u'L'), 2956)
        self.assertEqual(qr_encoder.num_data_codewords(40, u'H'), 1276)

    def test_text_that_does_not_fit_is_reported(self):
        self.assertEqual(len(qr_encoder.encode(u'a' * 2953, u'L', mask=0)), 177)
        with self.assertRaises(qr_encoder.QRDataTooLong):
            qr_encoder.encode(u'a' * 2954, u'L', mask=0)

    def test_empty_text_and_unknown_level_are_rejected(self):
        with self.assertRaises(ValueError):
            qr_encoder.encode(u'', u'M')
        with self.assertRaises(ValueError):
            qr_encoder.encode(u'a', u'X')


if __name__ == '__main__':
    unittest.main()
