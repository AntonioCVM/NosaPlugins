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




class CleanShareUrlTests(unittest.TestCase):
    def test_sharepoint_link_loses_tracking_parameters(self):
        from nosa_utils.qr_encoder import clean_share_url
        url = u'https://acme.sharepoint.com/sites/p/doc.pdf?id=%2Fa%2Fb&e=xyz&xsdata=VERYLONGTOKEN&sdata=more'
        cleaned, short = clean_share_url(url)
        self.assertTrue(short)
        self.assertIn(u'id=', cleaned)
        self.assertNotIn(u'xsdata', cleaned)

    def test_accents_and_order_of_kept_parameters_survive(self):
        from nosa_utils.qr_encoder import clean_share_url
        url = u'https://acme.sharepoint.com/x/doc.aspx?id=%2Fsites%2FCaf%C3%A9&xsdata=TOKENTOKENTOKEN&e=abc'
        cleaned, short = clean_share_url(url)
        self.assertTrue(short)
        self.assertEqual(cleaned, u'https://acme.sharepoint.com/x/doc.aspx?id=%2Fsites%2FCaf%C3%A9&e=abc')

    def test_userinfo_does_not_hide_the_host(self):
        from nosa_utils.qr_encoder import clean_share_url
        self.assertTrue(clean_share_url(u'https://u:pw@a.sharepoint.com/x?id=1&xsdata=AAAAAAAAAAAA')[1])
        self.assertEqual(clean_share_url(u'https://sharepoint.com@evil.com/x?a=1&b=2')[1], False)

    def test_other_sites_are_left_alone(self):
        from nosa_utils.qr_encoder import clean_share_url
        for url in (u'https://example.com/page?q=1&token=abc', u'https://maps.example.org/?lat=1&lon=2&z=9',
                    u'WIFI:T:WPA;S:net;P:pw;;', u'https://notsharepoint.com/x?a=1&b=2'):
            self.assertEqual(clean_share_url(url), (url, False))


if __name__ == '__main__':
    unittest.main()


class DirectPathUrlTests(unittest.TestCase):
    URL = (u'https://contoso.sharepoint.com/:f:/r/Shared%20Documents/Forms/AllItems.aspx?id=%2FShared%20Documents'
           u'%2FShared%20Data%2F1%2E%20Projects%2F12345%20%2D%20Example%20House%2F3%2E%20Published%2FCURRENT'
           u'&p=true&share=FAKETOKENFAKETOKENFAKETOKENFAKETOKENFAKETOKEN12')

    def test_library_link_becomes_the_folder_path(self):
        from nosa_utils.qr_encoder import direct_path_url
        direct, ok = direct_path_url(self.URL)
        self.assertTrue(ok)
        self.assertEqual(direct, u'https://contoso.sharepoint.com/Shared%20Documents/Shared%20Data/'
                                 u'1.%20Projects/12345%20-%20Example%20House/3.%20Published/CURRENT')

    def test_accents_stay_encoded(self):
        from nosa_utils.qr_encoder import direct_path_url
        url = u'https://a.sharepoint.com/sites/x/Forms/AllItems.aspx?id=%2Fsites%2Fx%2FCaf%C3%A9%2FPlanos&p=true&e=zzzzzz'
        self.assertEqual(direct_path_url(url), (u'https://a.sharepoint.com/sites/x/Caf%C3%A9/Planos', True))

    def test_other_links_are_untouched(self):
        from nosa_utils.qr_encoder import direct_path_url
        for url in (u'https://example.com/Forms/AllItems.aspx?id=%2Fa',
                    u'https://a.sharepoint.com/:f:/s/site/EsXXXXXXXX?e=abc',
                    u'https://a.sharepoint.com/Forms/AllItems.aspx?p=true',
                    u'https://a.sharepoint.com/Forms/AllItems.aspx?id=relative',
                    u'plain text'):
            self.assertEqual(direct_path_url(url), (url, False))

    def test_lowercase_escapes_and_other_hosts(self):
        from nosa_utils.qr_encoder import direct_path_url
        url = u'https://c-my.sharepoint.com/personal/a/_layouts/15/onedrive.aspx?p=1&id=%2fpersonal%2fa%2fDocs%2fPlanos'
        self.assertEqual(direct_path_url(url), (u'https://c-my.sharepoint.com/personal/a/Docs/Planos', True))

    def test_file_link_drops_the_parent(self):
        from nosa_utils.qr_encoder import direct_path_url
        url = u'https://c.sharepoint.com/sites/x/Forms/AllItems.aspx?id=%2Fsites%2Fx%2FDocs%2Ff%2Epdf&parent=%2Fsites%2Fx%2FDocs'
        self.assertEqual(direct_path_url(url), (u'https://c.sharepoint.com/sites/x/Docs/f.pdf', True))

    def test_literal_space_in_id_is_refused(self):
        from nosa_utils.qr_encoder import direct_path_url
        url = u'https://c.sharepoint.com/Forms/AllItems.aspx?id=/Shared Documents/a b/longer/than/the/direct/path/is'
        self.assertEqual(direct_path_url(url), (url, False))
