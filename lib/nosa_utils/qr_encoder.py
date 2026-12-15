# -*- coding: utf-8 -*-
"""Pure-Python QR Code encoder (IronPython 2.7 and CPython 3, no dependencies).

Adapted from "QR Code generator library" (Python) by Project Nayuki, reduced to
single-segment text encoding. https://www.nayuki.io/page/qr-code-generator-library

Copyright (c) Project Nayuki. (MIT License)

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:
- The above copyright notice and this permission notice shall be included in
  all copies or substantial portions of the Software.
- The Software is provided "as is", without warranty of any kind, express or
  implied, including but not limited to the warranties of merchantability,
  fitness for a particular purpose and noninfringement. In no event shall the
  authors or copyright holders be liable for any claim, damages or other
  liability, whether in an action of contract, tort or otherwise, arising from,
  out of or in connection with the Software or the use or other dealings in the
  Software.
"""
import collections
import re

ECC_LEVELS = (u'L', u'M', u'Q', u'H')
_FORMAT_BITS = {u'L': 1, u'M': 0, u'Q': 3, u'H': 2}

# Indexed [level][version]; index 0 is padding.
_ECC_CODEWORDS_PER_BLOCK = {
    u'L': (-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
           28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    u'M': (-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
           26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    u'Q': (-1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30,
           28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    u'H': (-1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28,
           30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
}
_NUM_BLOCKS = {
    u'L': (-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8,
           8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    u'M': (-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
           17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    u'Q': (-1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20,
           23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    u'H': (-1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25,
           25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
}

_DIGITS = u'0123456789'
_ALPHANUMERIC = u'0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:'
# mode -> (mode indicator, character-count bits for versions 1-9, 10-26, 27-40)
_MODES = {
    u'numeric': (0x1, (10, 12, 14)),
    u'alphanumeric': (0x2, (9, 11, 13)),
    u'byte': (0x4, (8, 16, 16)),
}

_MASKS = (
    lambda x, y: (x + y) % 2,
    lambda x, y: y % 2,
    lambda x, y: x % 3,
    lambda x, y: (x + y) % 3,
    lambda x, y: (x // 3 + y // 2) % 2,
    lambda x, y: x * y % 2 + x * y % 3,
    lambda x, y: (x * y % 2 + x * y % 3) % 2,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2,
)


class QRDataTooLong(ValueError):
    """The text does not fit in a version 40 symbol at the requested level."""


def encode(text, ecc=u'M', mask=None):
    """Return the symbol as a list of rows of booleans (True = dark module)."""
    if not text:
        raise ValueError(u'There is no text to encode.')
    if ecc not in _FORMAT_BITS:
        raise ValueError(u'Unknown error correction level: {}'.format(ecc))
    mode, bits, count = _segment(text)
    version = _smallest_version(mode, len(bits), count, ecc)
    codewords = _data_codewords(mode, bits, count, version, ecc)
    return _Symbol(version, ecc, codewords, mask).modules


def encode_layout(text, ecc=u'M'):
    """The symbol plus which codeword and block each module belongs to, to judge what damage it survives."""
    if not text:
        raise ValueError(u'There is no text to encode.')
    if ecc not in _FORMAT_BITS:
        raise ValueError(u'Unknown error correction level: {}'.format(ecc))
    mode, bits, count = _segment(text)
    version = _smallest_version(mode, len(bits), count, ecc)
    symbol = _Symbol(version, ecc, _data_codewords(mode, bits, count, version, ecc), None)
    return {'modules': symbol.modules, 'codeword_at': symbol.codeword_at, 'block_of': symbol.block_of,
            'blocks': symbol.blocks_count, 'ec_per_block': symbol.ecc_length, 'version': version, 'ecc': ecc}


def _append(bits, value, length):
    for i in range(length - 1, -1, -1):
        bits.append((value >> i) & 1)


def _segment(text):
    """Return (mode, payload bits, character count) for the whole text."""
    bits = []
    if all(c in _DIGITS for c in text):
        for i in range(0, len(text), 3):
            chunk = text[i:i + 3]
            _append(bits, int(chunk), len(chunk) * 3 + 1)
        return u'numeric', bits, len(text)
    if all(c in _ALPHANUMERIC for c in text):
        for i in range(0, len(text) - 1, 2):
            _append(bits, _ALPHANUMERIC.index(text[i]) * 45 + _ALPHANUMERIC.index(text[i + 1]), 11)
        if len(text) % 2:
            _append(bits, _ALPHANUMERIC.index(text[-1]), 6)
        return u'alphanumeric', bits, len(text)
    data = bytearray(text.encode('utf-8'))
    for byte in data:
        _append(bits, byte, 8)
    return u'byte', bits, len(data)


def _count_bits(mode, version):
    return _MODES[mode][1][(version + 7) // 17]


def _smallest_version(mode, payload_bits, count, ecc):
    for version in range(1, 41):
        width = _count_bits(mode, version)
        capacity = num_data_codewords(version, ecc) * 8
        if count < (1 << width) and 4 + width + payload_bits <= capacity:
            return version
    raise QRDataTooLong(u'The text is too long for a QR code at level {}.'.format(ecc))


def _data_codewords(mode, payload, count, version, ecc):
    capacity = num_data_codewords(version, ecc) * 8
    bits = []
    _append(bits, _MODES[mode][0], 4)
    _append(bits, count, _count_bits(mode, version))
    bits.extend(payload)
    _append(bits, 0, min(4, capacity - len(bits)))
    _append(bits, 0, -len(bits) % 8)
    pad = 0xEC
    while len(bits) < capacity:
        _append(bits, pad, 8)
        pad ^= 0xEC ^ 0x11
    result = bytearray(len(bits) // 8)
    for i, bit in enumerate(bits):
        result[i >> 3] |= bit << (7 - (i & 7))
    return result


def _num_raw_data_modules(version):
    result = (16 * version + 128) * version + 64
    if version >= 2:
        aligns = version // 7 + 2
        result -= (25 * aligns - 10) * aligns - 55
        if version >= 7:
            result -= 36
    return result


def num_data_codewords(version, ecc):
    return (_num_raw_data_modules(version) // 8
            - _ECC_CODEWORDS_PER_BLOCK[ecc][version] * _NUM_BLOCKS[ecc][version])


def _gf_multiply(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree):
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_multiply(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_multiply(root, 0x02)
    return result


def _rs_remainder(data, divisor):
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        if factor:
            for i, coefficient in enumerate(divisor):
                result[i] ^= _gf_multiply(coefficient, factor)
    return result


class _Symbol(object):

    def __init__(self, version, ecc, data, mask):
        self.version = version
        self.ecc = ecc
        self.size = version * 4 + 17
        self.modules = [[False] * self.size for _ in range(self.size)]
        self._function = [[False] * self.size for _ in range(self.size)]
        self.codeword_at = [[None] * self.size for _ in range(self.size)]
        self.block_of = []
        self._draw_function_patterns()
        self._draw_codewords(self._interleave(data))
        if mask is None:
            best = None
            for candidate in range(8):
                self._apply_mask(candidate)
                self._draw_format_bits(candidate)
                penalty = self._penalty()
                if best is None or penalty < best:
                    mask, best = candidate, penalty
                self._apply_mask(candidate)  # XOR again to undo
        self._apply_mask(mask)
        self._draw_format_bits(mask)

    def _set(self, x, y, dark):
        self.modules[y][x] = bool(dark)
        self._function[y][x] = True

    def _draw_function_patterns(self):
        size = self.size
        for i in range(size):
            self._set(6, i, i % 2 == 0)
            self._set(i, 6, i % 2 == 0)
        for x, y in ((3, 3), (size - 4, 3), (3, size - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    if 0 <= x + dx < size and 0 <= y + dy < size:
                        self._set(x + dx, y + dy, max(abs(dx), abs(dy)) not in (2, 4))
        positions = self._alignment_positions()
        last = len(positions) - 1
        for i, x in enumerate(positions):
            for j, y in enumerate(positions):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self._set(x + dx, y + dy, max(abs(dx), abs(dy)) != 1)
        self._draw_format_bits(0)
        self._draw_version()

    def _alignment_positions(self):
        if self.version == 1:
            return []
        number = self.version // 7 + 2
        step = (self.version * 8 + number * 3 + 5) // (number * 4 - 4) * 2
        result = [self.size - 7 - i * step for i in range(number - 1)] + [6]
        return list(reversed(result))

    def _draw_format_bits(self, mask):
        data = _FORMAT_BITS[self.ecc] << 3 | mask
        remainder = data
        for _ in range(10):
            remainder = (remainder << 1) ^ ((remainder >> 9) * 0x537)
        bits = (data << 10 | remainder) ^ 0x5412

        def bit(i):
            return (bits >> i) & 1

        size = self.size
        for i in range(6):
            self._set(8, i, bit(i))
        self._set(8, 7, bit(6))
        self._set(8, 8, bit(7))
        self._set(7, 8, bit(8))
        for i in range(9, 15):
            self._set(14 - i, 8, bit(i))
        for i in range(8):
            self._set(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self._set(8, size - 15 + i, bit(i))
        self._set(8, size - 8, True)

    def _draw_version(self):
        if self.version < 7:
            return
        remainder = self.version
        for _ in range(12):
            remainder = (remainder << 1) ^ ((remainder >> 11) * 0x1F25)
        bits = self.version << 12 | remainder
        for i in range(18):
            a = self.size - 11 + i % 3
            b = i // 3
            self._set(a, b, (bits >> i) & 1)
            self._set(b, a, (bits >> i) & 1)

    def _interleave(self, data):
        blocks_count = _NUM_BLOCKS[self.ecc][self.version]
        ecc_length = _ECC_CODEWORDS_PER_BLOCK[self.ecc][self.version]
        raw = _num_raw_data_modules(self.version) // 8
        short_blocks = blocks_count - raw % blocks_count
        short_length = raw // blocks_count
        divisor = _rs_divisor(ecc_length)
        blocks = []
        offset = 0
        for i in range(blocks_count):
            length = short_length - ecc_length + (0 if i < short_blocks else 1)
            chunk = list(data[offset:offset + length])
            offset += length
            parity = _rs_remainder(chunk, divisor)
            if i < short_blocks:
                chunk.append(0)  # placeholder, skipped below
            blocks.append(chunk + parity)
        result = []
        for i in range(len(blocks[0])):
            for j, block in enumerate(blocks):
                if i != short_length - ecc_length or j >= short_blocks:
                    result.append(block[i])
                    self.block_of.append(j)
        self.ecc_length = ecc_length
        self.blocks_count = blocks_count
        return result

    def _draw_codewords(self, data):
        size = self.size
        total = len(data) * 8
        i = 0
        for right in range(size - 1, 0, -2):
            if right <= 6:
                right -= 1
            upward = (right + 1) & 2 == 0
            for step in range(size):
                y = size - 1 - step if upward else step
                for x in (right, right - 1):
                    if not self._function[y][x] and i < total:
                        self.modules[y][x] = bool((data[i >> 3] >> (7 - (i & 7))) & 1)
                        self.codeword_at[y][x] = i >> 3
                        i += 1

    def _apply_mask(self, mask):
        test = _MASKS[mask]
        for y in range(self.size):
            row = self.modules[y]
            reserved = self._function[y]
            for x in range(self.size):
                if not reserved[x] and test(x, y) == 0:
                    row[x] = not row[x]

    def _penalty(self):
        size = self.size
        modules = self.modules
        columns = [[modules[y][x] for y in range(size)] for x in range(size)]
        result = 0
        for line in modules + columns:
            result += self._line_penalty(line)
        for y in range(size - 1):
            upper, lower = modules[y], modules[y + 1]
            for x in range(size - 1):
                if upper[x] == upper[x + 1] == lower[x] == lower[x + 1]:
                    result += 3
        dark = sum(row.count(True) for row in modules)
        total = size * size
        result += ((abs(dark * 20 - total * 10) + total - 1) // total - 1) * 10
        return result

    def _line_penalty(self, line):
        """Runs of one colour and finder-like patterns along a row or column."""
        result = 0
        colour = False
        run = 0
        history = collections.deque([0] * 7, 7)
        for module in line:
            if module == colour:
                run += 1
                if run == 5:
                    result += 3
                elif run > 5:
                    result += 1
            else:
                self._add_run(run, history)
                if not colour:
                    result += _finder_like(history) * 40
                colour = module
                run = 1
        if colour:
            self._add_run(run, history)
            run = 0
        self._add_run(run + self.size, history)
        return result + _finder_like(history) * 40

    def _add_run(self, run, history):
        if history[0] == 0:
            run += self.size  # light border before the first run
        history.appendleft(run)


def _finder_like(history):
    n = history[1]
    core = n > 0 and history[2] == history[4] == history[5] == n and history[3] == n * 3
    if not core:
        return 0
    return ((1 if history[0] >= n * 4 and history[6] >= n else 0)
            + (1 if history[6] >= n * 4 and history[0] >= n else 0))


_SHARE_HOSTS = (u'sharepoint.com', u'onedrive.live.com', u'1drv.ms', u'sharepoint.us')
_KEEP_PARAMS = (u'id', u'file', u'source', u'action', u'e', u'cid', u'sourcedoc')


def clean_share_url(url):
    """Drop tracking parameters from SharePoint/OneDrive links only: (url, shortened). Other URLs are untouched."""
    try:
        try:
            from urllib.parse import urlparse, urlunparse
        except ImportError:
            from urlparse import urlparse, urlunparse  # noqa: F821
        parsed = urlparse(url)
        host = (parsed.hostname or u'').lower()
        if not parsed.scheme or not any(host == h or host.endswith(u'.' + h) for h in _SHARE_HOSTS):
            return url, False
        if not parsed.query:
            return url, False
        # keep the raw pieces: decoding and re-encoding corrupts accents on IronPython 2.7
        kept = [piece for piece in parsed.query.split(u'&')
                if piece.split(u'=', 1)[0].lower() in _KEEP_PARAMS]
        cleaned = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params,
                              u'&'.join(kept), u''))
        if len(cleaned) < len(url):
            return cleaned, True
    except Exception:  # nosa-lint: disable=NOSA006 - a URL that cannot be parsed is encoded as typed
        pass
    return url, False


_DIRECT_PATH_HOSTS = (u'sharepoint.com', u'sharepoint.us')
_LIBRARY_VIEWS = (u'allitems.aspx', u'onedrive.aspx')
_NEEDLESS_ESCAPES = ((u'%2F', u'/'), (u'%2E', u'.'), (u'%2D', u'-'), (u'%5F', u'_'))


def direct_path_url(url):
    """SharePoint library-view link (...AllItems.aspx?id=<path>) as the plain folder or file path: (url, converted).

    The result carries no sharing token, so it opens only for people who already have access to the folder.
    """
    try:
        try:
            from urllib.parse import urlparse
        except ImportError:
            from urlparse import urlparse  # noqa: F821
        parsed = urlparse(url)
        host = (parsed.hostname or u'').lower()
        if parsed.scheme not in (u'http', u'https') or not any(
                host == h or host.endswith(u'.' + h) for h in _DIRECT_PATH_HOSTS):
            return url, False
        if not any(parsed.path.lower().endswith(view) for view in _LIBRARY_VIEWS):
            return url, False
        raw = None
        for piece in parsed.query.split(u'&'):
            if piece[:3].lower() == u'id=':
                raw = piece[3:]
                break
        if not raw:
            return url, False
        # raw pieces only: decoding and re-encoding corrupts accents on IronPython 2.7
        for escaped, plain in _NEEDLESS_ESCAPES:
            raw = re.sub(re.escape(escaped), plain, raw, flags=re.IGNORECASE)
        if not raw.startswith(u'/') or u' ' in raw:
            return url, False
        direct = u'{}://{}{}'.format(parsed.scheme, parsed.netloc, raw)
        if len(direct) < len(url):
            return direct, True
    except Exception:  # nosa-lint: disable=NOSA006 - a URL that cannot be parsed is encoded as typed
        pass
    return url, False
