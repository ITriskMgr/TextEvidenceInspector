"""PDF text and structure extraction (offline, standard library only).

What is read
  * Cross-reference tables and streams (with the /Prev chain), object streams,
    and a full-file object scan as a fallback for damaged cross-references.
  * Filters: FlateDecode (with PNG/TIFF predictors), LZWDecode, ASCIIHexDecode,
    ASCII85Decode, RunLengthDecode. Image filters are never decoded.
  * The page tree with inherited resources, page content streams and form
    XObjects. Text is decoded through /ToUnicode maps first, then through the
    font encoding (/Encoding, /Differences and glyph names), then through
    UCS-2/UTF-16 CMaps for CID fonts.
  * Annotations (comments part), form field values (text_boxes part), document
    information, XMP metadata, attachments, JavaScript actions, optional
    content, signatures and incremental updates.

How text is assembled
  PDF stores positioned glyphs, not words or lines. Spaces and line breaks are
  reconstructed from glyph positions: a gap wider than a fraction of the font
  size becomes a space, a baseline change becomes a line break, a larger one a
  paragraph break. Text follows content-stream order; reading order is not
  verified. Typographic ligature characters (U+FB00 to U+FB06) produced by the
  font mapping are expanded to their letters, because the ligature is a
  rendering choice and would otherwise split words; the report says so.

What is reported as visually hidden
  Glyphs drawn in an invisible rendering mode (Tr 3 or 7), filled in white,
  drawn smaller than 1 point, or placed outside the page box. The page is not
  rendered: text hidden behind images, by clipping or by colour matching a
  non-white background is not detected.

Nothing is executed or fetched: JavaScript, links, launch actions and
external file references are only counted. Encrypted files are refused.
"""
from __future__ import annotations

import base64
import math
import re
import unicodedata as ud
import zlib
from typing import Any, Dict, List, Optional, Tuple

from . import (MAX_CONTAINER_BYTES, MAX_MEMBER_BYTES, DocumentError, Extraction, MetadataField,
               StructureItem, TextBuilder, safe_xml)
from .aiterms import mentions_ai

EXTRACTOR = "pdf-1"
MAX_OBJECTS = 500_000
MAX_NESTING = 100
MAX_PAGES = 20_000
MAX_FORM_DEPTH = 12
MAX_OPERATORS = 8_000_000                # about 11 s of interpretation at worst
MAX_DECODED_TOTAL = 4 * MAX_CONTAINER_BYTES
MAX_TEXT_CHARS = 2_000_000                # above the 2,000,000-byte analysis limit whatever the encoding
MAX_CMAP_RANGE = 65_536
MAX_PREDICTED_BYTES = 16 * 1024 * 1024    # predictors appear on xref streams and images
MAX_CMAP_ENTRIES = 1_200_000             # mappings kept per CMap

WS = b"\x00\t\n\x0c\r "
_TOKEN = re.compile(rb"""
    (?P<ws>[\x00\t\n\x0c\r ]+|%[^\r\n]*)
  | (?P<num>[+-]?(?:\d+\.?\d*|\.\d+))(?![^\x00\t\n\x0c\r ()<>\[\]{}/%])
  | (?P<name>/[^\x00\t\n\x0c\r ()<>\[\]{}/%]*)
  | (?P<dopen><<) | (?P<dclose>>>)
  | (?P<hex><[0-9A-Fa-f\x00\t\n\x0c\r ]*>)
  | (?P<lstr>\()
  | (?P<delim>[\[\]{}])
  | (?P<kw>[^\x00\t\n\x0c\r ()<>\[\]{}/%]+)
  | (?P<bad>.)
""", re.X | re.S)
_ESCAPES = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12,
            ord("("): 40, ord(")"): 41, ord("\\"): 92}
_OBJ_HEADER = re.compile(rb"(\d+)[\x00\t\n\x0c\r ]+(\d+)[\x00\t\n\x0c\r ]+obj(?![A-Za-z])")
_SCAN_OBJ = re.compile(rb"(?<![0-9])(\d{1,10})[\x00\t\n\x0c\r ]+(\d{1,5})[\x00\t\n\x0c\r ]+obj(?![A-Za-z])")


class Name(str):
    """A PDF name (without the leading slash)."""


class Op(str):
    """A content-stream operator or a bare keyword."""


class Ref(tuple):
    @property
    def num(self) -> int:
        return self[0]


class Stream:
    __slots__ = ("dict", "raw")

    def __init__(self, d: dict, raw: bytes):
        self.dict = d
        self.raw = raw


class _Lexer:
    def __init__(self, data: bytes, pos: int = 0, end: Optional[int] = None):
        self.data = data
        self.pos = pos
        self.end = len(data) if end is None else end
        self.depth = 0

    def token(self):
        """Next (kind, value) or (None, None) at the end."""
        data = self.data
        while self.pos < self.end:
            m = _TOKEN.match(data, self.pos, self.end)
            if not m:
                return None, None
            kind = m.lastgroup
            self.pos = m.end()
            if kind == "ws":
                continue
            raw = m.group(kind)
            if kind == "num":
                return "num", (float(raw) if b"." in raw else int(raw))
            if kind == "name":
                return "name", Name(_name(raw[1:]))
            if kind == "hex":
                digits = re.sub(rb"[^0-9A-Fa-f]", b"", raw)
                if len(digits) % 2:
                    digits += b"0"
                return "str", bytes.fromhex(digits.decode("ascii"))
            if kind == "lstr":
                return "str", self._literal()
            if kind in ("dopen", "dclose", "delim"):
                return kind if kind != "delim" else raw.decode(), raw
            if kind == "kw":
                return "kw", raw.decode("latin-1")
            return "bad", raw
        return None, None

    def _literal(self) -> bytes:
        data, i, end = self.data, self.pos, self.end
        out = bytearray()
        depth = 1
        while i < end:
            c = data[i]
            if c == 0x5C:  # backslash
                i += 1
                if i >= end:
                    break
                c = data[i]
                if c in _ESCAPES:
                    out.append(_ESCAPES[c])
                    i += 1
                elif 0x30 <= c <= 0x37:
                    j = i
                    while j < end and j < i + 3 and 0x30 <= data[j] <= 0x37:
                        j += 1
                    out.append(int(data[i:j], 8) & 0xFF)
                    i = j
                elif c == 0x0D:
                    i += 2 if i + 1 < end and data[i + 1] == 0x0A else 1
                elif c == 0x0A:
                    i += 1
                else:
                    out.append(c)
                    i += 1
                continue
            if c == 0x28:
                depth += 1
            elif c == 0x29:
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            out.append(c)
            i += 1
        self.pos = i
        return bytes(out)

    def parse(self, refs: bool = True, first=None):
        """Parse one object. Returns (ok, value); ok is False at end of input."""
        kind, value = first if first is not None else self.token()
        if kind is None:
            return False, None
        if kind == "num":
            if refs and isinstance(value, int) and value >= 0:
                save = self.pos
                k2, v2 = self.token()
                if k2 == "num" and isinstance(v2, int):
                    k3, v3 = self.token()
                    if k3 == "kw" and v3 == "R":
                        return True, Ref((value, v2))
                self.pos = save
            return True, value
        if kind in ("name", "str"):
            return True, value
        if kind == "[":
            self.depth += 1
            if self.depth > MAX_NESTING:
                raise DocumentError("doc.too_complex")
            out = []
            while True:
                k, v = self.token()
                if k is None or k == "]":
                    break
                ok, item = self.parse(refs, (k, v))
                if ok:
                    out.append(item)
            self.depth -= 1
            return True, out
        if kind == "dopen":
            self.depth += 1
            if self.depth > MAX_NESTING:
                raise DocumentError("doc.too_complex")
            out = {}
            while True:
                k, v = self.token()
                if k is None or k == "dclose":
                    break
                if k != "name":
                    continue
                k2, v2 = self.token()
                if k2 is None or k2 == "dclose":
                    out[v] = None
                    break
                ok, item = self.parse(refs, (k2, v2))
                out[v] = item
            self.depth -= 1
            return True, out
        if kind == "kw":
            if value == "true":
                return True, True
            if value == "false":
                return True, False
            if value == "null":
                return True, None
            return True, Op(value)
        return True, None


def _name(raw: bytes) -> str:
    if b"#" in raw:
        raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


# --------------------------------------------------------------------------- filters

def _png_unpredict(data: bytes, colors: int, bpc: int, columns: int) -> bytes:
    bpp = max(1, (colors * bpc + 7) // 8)
    row_len = (colors * bpc * columns + 7) // 8
    out = bytearray()
    prev = bytearray(row_len)
    i = 0
    while i < len(data):
        ftype = data[i]
        row = bytearray(data[i + 1:i + 1 + row_len])
        i += 1 + row_len
        if len(row) < row_len:
            row.extend(b"\0" * (row_len - len(row)))
        if ftype == 1:
            for j in range(bpp, row_len):
                row[j] = (row[j] + row[j - bpp]) & 0xFF
        elif ftype == 2:
            for j in range(row_len):
                row[j] = (row[j] + prev[j]) & 0xFF
        elif ftype == 3:
            for j in range(row_len):
                left = row[j - bpp] if j >= bpp else 0
                row[j] = (row[j] + ((left + prev[j]) >> 1)) & 0xFF
        elif ftype == 4:
            for j in range(row_len):
                a = row[j - bpp] if j >= bpp else 0
                b = prev[j]
                c = prev[j - bpp] if j >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[j] = (row[j] + pred) & 0xFF
        out += row
        prev = row
    return bytes(out)


def _tiff_unpredict(data: bytes, colors: int, columns: int) -> bytes:
    row_len = colors * columns
    out = bytearray(data)
    for start in range(0, len(out), row_len):
        for j in range(start + colors, min(start + row_len, len(out))):
            out[j] = (out[j] + out[j - colors]) & 0xFF
    return bytes(out)


def _flate(data: bytes, limit: int) -> bytes:
    for wbits in (15, -15):
        d = zlib.decompressobj(wbits)
        out = bytearray()
        try:
            for i in range(0, len(data), 1 << 16):
                out += d.decompress(data[i:i + (1 << 16)], limit - len(out) + 1)
                if d.unconsumed_tail or len(out) > limit:
                    raise DocumentError("doc.too_large")
            out += d.flush()
            return bytes(out)
        except zlib.error:
            if out:
                return bytes(out)      # damaged tail: keep what decoded
            continue
    raise DocumentError("doc.malformed")


def _lzw(data: bytes, early: int, limit: int) -> bytes:
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    bits, buf, nbits, prev = 9, 0, 0, None
    for byte in data:
        buf = (buf << 8) | byte
        nbits += 8
        while nbits >= bits:
            nbits -= bits
            code = (buf >> nbits) & ((1 << bits) - 1)
            if code == 256:
                table = table[:258]
                bits, prev = 9, None
                continue
            if code == 257:
                return bytes(out)
            if prev is None:
                entry = table[code] if code < len(table) else b""
            elif code < len(table):
                entry = table[code]
                table.append(prev + entry[:1])
            else:
                entry = prev + prev[:1]
                table.append(entry)
            out += entry
            if len(out) > limit:
                raise DocumentError("doc.too_large")
            prev = entry
            if len(table) + early >= (1 << bits) and bits < 12:
                bits += 1
    return bytes(out)


def _a85(data: bytes) -> bytes:
    data = re.sub(rb"[\x00\t\n\x0c\r ]", b"", data)
    if data.startswith(b"<~"):
        data = data[2:]
    end = data.find(b"~>")
    if end >= 0:
        data = data[:end]
    try:
        return base64.a85decode(data)
    except ValueError:
        raise DocumentError("doc.malformed") from None


def _runlength(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        n = data[i]
        i += 1
        if n == 128:
            break
        if n < 128:
            out += data[i:i + n + 1]
            i += n + 1
        else:
            out += data[i:i + 1] * (257 - n)
            i += 1
    return bytes(out)


IMAGE_FILTERS = {"DCTDecode": "jpeg", "DCT": "jpeg", "JPXDecode": "jpx", "CCITTFaxDecode": "ccitt",
                 "CCF": "ccitt", "JBIG2Decode": "jbig2"}


# --------------------------------------------------------------------------- document

FATAL_CODES = frozenset({"doc.pdf_encrypted", "doc.too_large", "doc.too_complex"})


class _Doc:
    def __init__(self, data: bytes):
        self.data = data
        head = data.find(b"%PDF-", 0, 1024)
        if head < 0:
            raise DocumentError("doc.pdf_invalid")
        m = re.match(rb"%PDF-(\d\.\d)", data[head:head + 16])
        self.version = m.group(1).decode() if m else "?"
        self.base = head
        self.xref: Dict[int, Any] = {}          # num -> offset | ("stm", stmnum, index) | None
        self.trailer: Dict[str, Any] = {}
        self.cache: Dict[int, Any] = {}
        self.decoded_total = 0
        self.undecodable_streams = 0
        self._resolving = set()
        self._scanned = False
        try:
            self._load_xref()
            root = self.get(self.trailer.get("Root"))
            if not isinstance(root, dict) or not isinstance(self.get(root.get("Pages")), dict):
                raise DocumentError("doc.malformed")
        except DocumentError as exc:
            if exc.code in FATAL_CODES:
                raise
            self._scan()
        except (ValueError, IndexError, KeyError, TypeError):
            self._scan()

    # ---- cross-reference
    def _load_xref(self) -> None:
        tail = self.data[-4096:]
        idx = tail.rfind(b"startxref")
        if idx < 0:
            raise DocumentError("doc.malformed")
        m = re.match(rb"startxref[\x00\t\n\x0c\r ]+(\d+)", tail[idx:])
        if not m:
            raise DocumentError("doc.malformed")
        offset = int(m.group(1))
        seen = set()
        while offset is not None:
            if offset in seen or len(seen) > 1000:
                break
            seen.add(offset)
            offset = self._read_section(self._fix_offset(offset))

    def _fix_offset(self, offset: int) -> int:
        pos = offset + self.base if self.base and not self._looks_like_xref(offset) else offset
        return pos

    def _looks_like_xref(self, offset: int) -> bool:
        chunk = self.data[offset:offset + 32].lstrip(WS)
        return chunk.startswith(b"xref") or bool(_OBJ_HEADER.match(chunk))

    def _merge_trailer(self, d: dict) -> None:
        if d.get("Encrypt") is not None:
            # Checked before any object is read: with encryption, object streams and strings are
            # ciphertext and every later lookup would fail in confusing ways.
            raise DocumentError("doc.pdf_encrypted")
        for k, v in d.items():
            if k not in self.trailer and k not in ("Prev", "XRefStm", "Size", "W", "Index", "Length",
                                                   "Filter", "DecodeParms", "Type"):
                self.trailer[k] = v

    def _read_section(self, offset: int) -> Optional[int]:
        data = self.data
        pos = offset
        while pos < len(data) and data[pos] in WS:
            pos += 1
        if data.startswith(b"xref", pos):
            lex = _Lexer(data, pos + 4)
            while True:
                k, start = lex.token()
                if k == "kw" and start == "trailer":
                    break
                if k != "num":
                    raise DocumentError("doc.malformed")
                k2, count = lex.token()
                if k2 != "num":
                    raise DocumentError("doc.malformed")
                if count > MAX_OBJECTS:
                    raise DocumentError("doc.too_complex")
                for i in range(int(count)):
                    _, off = lex.token()
                    _, gen = lex.token()
                    _, flag = lex.token()
                    num = int(start) + i
                    if num not in self.xref:
                        self.xref[num] = int(off) if flag == "n" else None
            ok, trailer = lex.parse()
            if not isinstance(trailer, dict):
                raise DocumentError("doc.malformed")
            self._merge_trailer(trailer)
            if isinstance(trailer.get("XRefStm"), int):
                try:
                    self._read_section(self._fix_offset(trailer["XRefStm"]))
                except DocumentError as exc:
                    if exc.code in FATAL_CODES:
                        raise
            prev = trailer.get("Prev")
            return int(prev) if isinstance(prev, (int, float)) else None
        m = _OBJ_HEADER.match(data, pos)
        if not m:
            raise DocumentError("doc.malformed")
        obj = self._parse_at(pos)
        if not isinstance(obj, Stream) or obj.dict.get("Type") != "XRef":
            raise DocumentError("doc.malformed")
        d = obj.dict
        raw = self.decode(obj)
        if raw is None:
            raise DocumentError("doc.malformed")
        w = [int(x) for x in d.get("W", [])]
        if len(w) != 3 or sum(w) <= 0:
            raise DocumentError("doc.malformed")
        index = d.get("Index") or [0, d.get("Size", 0)]
        rec = sum(w)
        p = 0
        for j in range(0, len(index) - 1, 2):
            start, count = int(index[j]), int(index[j + 1])
            if count > MAX_OBJECTS:
                raise DocumentError("doc.too_complex")
            for i in range(count):
                if p + rec > len(raw):
                    break
                fields = []
                q = p
                for width in w:
                    fields.append(int.from_bytes(raw[q:q + width], "big") if width else None)
                    q += width
                p += rec
                typ = fields[0] if w[0] else 1
                num = start + i
                if num in self.xref:
                    continue
                if typ == 1:
                    self.xref[num] = fields[1]
                elif typ == 2:
                    self.xref[num] = ("stm", fields[1], fields[2] or 0)
                elif typ == 0:
                    self.xref[num] = None
        self._merge_trailer(d)
        prev = d.get("Prev")
        return int(prev) if isinstance(prev, (int, float)) else None

    def _scan(self) -> None:
        """Rebuild the cross-reference by scanning the file (last definition wins)."""
        if self._scanned:
            return
        self._scanned = True
        data = self.data
        self.xref = {}
        self.cache = {}
        trailer: Dict[str, Any] = {}
        entries: List[Tuple[int, int]] = []
        for m in _SCAN_OBJ.finditer(data):
            entries.append((m.start(), int(m.group(1))))
            if len(entries) > MAX_OBJECTS:
                raise DocumentError("doc.too_complex")
        for pos, num in entries:
            self.xref[num] = pos
        for m in re.finditer(rb"trailer[\x00\t\n\x0c\r ]*<<", data):
            lex = _Lexer(data, m.end() - 2)
            try:
                ok, t = lex.parse()
            except DocumentError:
                continue
            if isinstance(t, dict):
                if t.get("Encrypt") is not None:
                    raise DocumentError("doc.pdf_encrypted")
                trailer.update(t)
        for pos, num in entries:
            try:
                obj = self.get(Ref((num, 0)))
            except DocumentError as exc:
                if exc.code in FATAL_CODES:
                    raise
                continue
            if isinstance(obj, Stream):
                typ = obj.dict.get("Type")
                if typ == "XRef":
                    if obj.dict.get("Encrypt") is not None:
                        raise DocumentError("doc.pdf_encrypted")
                    trailer.update({k: v for k, v in obj.dict.items() if k in ("Root", "Info", "ID")})
                elif typ == "ObjStm":
                    try:
                        inner_nums = self._objstm_numbers(num)
                    except DocumentError as exc:
                        if exc.code in FATAL_CODES:
                            raise
                        inner_nums = []
                    except (ValueError, IndexError, KeyError, TypeError):
                        inner_nums = []
                    for inner in inner_nums:
                        if self.xref.get(inner) is None or not isinstance(self.xref.get(inner), int) or \
                                self.xref[inner] < pos:
                            self.xref[inner] = ("stm", num, None)
            elif isinstance(obj, dict) and obj.get("Type") == "Catalog" and "Root" not in trailer:
                trailer["Root"] = Ref((num, 0))
        self.trailer = {k: v for k, v in trailer.items() if k in ("Root", "Info", "Encrypt", "ID")}
        self.cache = {}
        root = self.get(self.trailer.get("Root"))
        if not isinstance(root, dict):
            raise DocumentError("doc.pdf_invalid")

    def _objstm_numbers(self, stmnum: int) -> List[int]:
        stm = self.get(Ref((stmnum, 0)))
        if not isinstance(stm, Stream):
            return []
        raw = self.decode(stm)
        if raw is None:
            return []
        n = int(stm.dict.get("N", 0) or 0)
        lex = _Lexer(raw, 0, int(stm.dict.get("First", 0) or 0))
        nums = []
        for _ in range(n):
            k, num = lex.token()
            k2, _ = lex.token()
            if k != "num" or k2 != "num":
                break
            nums.append(int(num))
        return nums

    # ---- objects
    def get(self, obj):
        """Resolve indirect references (one level at a time until direct)."""
        hops = 0
        while isinstance(obj, Ref):
            obj = self._resolve(obj.num)
            hops += 1
            if hops > 32:
                return None
        return obj

    def _resolve(self, num: int):
        if num in self.cache:
            return self.cache[num]
        if num in self._resolving:
            return None
        loc = self.xref.get(num)
        if loc is None:
            return None
        self._resolving.add(num)
        failed = False
        try:
            if isinstance(loc, tuple):
                obj = self._from_objstm(num, loc[1], loc[2])
            else:
                obj = self._parse_at(self._fix_offset(loc), num)
        except DocumentError as exc:
            if exc.code in ("doc.too_large", "doc.too_complex", "doc.pdf_encrypted"):
                raise
            obj, failed = None, True
        finally:
            self._resolving.discard(num)
        if failed and not self._scanned and not isinstance(loc, tuple):
            # A wrong offset: rebuild by scanning, then retry once.
            self._scan()
            return self._resolve(num)
        if len(self.cache) > MAX_OBJECTS:
            raise DocumentError("doc.too_complex")
        self.cache[num] = obj
        return obj

    def _parse_at(self, pos: int, expect: Optional[int] = None):
        data = self.data
        while pos < len(data) and data[pos] in WS:
            pos += 1
        m = _OBJ_HEADER.match(data, pos)
        if not m or (expect is not None and int(m.group(1)) != expect):
            raise DocumentError("doc.malformed")
        lex = _Lexer(data, m.end())
        ok, obj = lex.parse()
        if not isinstance(obj, dict):
            return obj
        k, v = lex.token()
        if k != "kw" or v != "stream":
            return obj
        start = lex.pos
        if data.startswith(b"\r\n", start):
            start += 2
        elif data[start:start + 1] in (b"\n", b"\r"):
            start += 1
        length = obj.get("Length")
        if isinstance(length, Ref):
            length = self.get(length)
        end = None
        if isinstance(length, int) and 0 <= length <= len(data) - start:
            tail = data[start + length:start + length + 32].lstrip(WS)
            if tail.startswith(b"endstream"):
                end = start + length
        if end is None:
            found = data.find(b"endstream", start)
            if found < 0:
                raise DocumentError("doc.malformed")
            end = found
            if data[end - 2:end] == b"\r\n":
                end -= 2
            elif data[end - 1:end] in (b"\n", b"\r"):
                end -= 1
        return Stream(obj, data[start:end])

    def _from_objstm(self, num: int, stmnum: int, index: Optional[int]):
        stm = self.get(Ref((stmnum, 0)))
        if not isinstance(stm, Stream):
            return None
        raw = self.decode(stm)
        if raw is None:
            return None
        first = int(stm.dict.get("First", 0) or 0)
        n = int(stm.dict.get("N", 0) or 0)
        lex = _Lexer(raw, 0, first)
        pairs = []
        for _ in range(min(n, MAX_OBJECTS)):
            k, a = lex.token()
            k2, b = lex.token()
            if k != "num" or k2 != "num":
                break
            pairs.append((int(a), int(b)))
        hit = None
        if index is not None and index < len(pairs) and pairs[index][0] == num:
            hit = pairs[index][1]
        else:
            hit = next((off for onum, off in pairs if onum == num), None)
        if hit is None:
            return None
        ok, obj = _Lexer(raw, first + hit).parse()
        return obj

    # ---- streams
    def decode(self, stm: Stream) -> Optional[bytes]:
        """Decoded bytes, or None for image data and unsupported filters."""
        d = stm.dict
        filters = self.get(d.get("Filter"))
        params = self.get(d.get("DecodeParms"))
        if filters is None:
            filters = []
        elif not isinstance(filters, list):
            filters = [filters]
        if not isinstance(params, list):
            params = [params] * len(filters)
        data = stm.raw
        limit = MAX_MEMBER_BYTES
        for i, f in enumerate(filters):
            f = self.get(f)
            p = self.get(params[i]) if i < len(params) else None
            p = p if isinstance(p, dict) else {}
            if f in ("FlateDecode", "Fl"):
                data = _flate(data, limit)
            elif f in ("LZWDecode", "LZW"):
                data = _lzw(data, int(p.get("EarlyChange", 1)), limit)
            elif f in ("ASCIIHexDecode", "AHx"):
                digits = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">", 1)[0])
                data = bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())
            elif f in ("ASCII85Decode", "A85"):
                data = _a85(data)
            elif f in ("RunLengthDecode", "RL"):
                data = _runlength(data)
            elif f in ("Crypt",):
                raise DocumentError("doc.pdf_encrypted")
            else:
                if not (isinstance(f, str) and f in IMAGE_FILTERS):
                    self.undecodable_streams += 1
                return None
            if f in ("FlateDecode", "Fl", "LZWDecode", "LZW"):
                pred = int(p.get("Predictor", 1) or 1)
                if pred >= 2 and len(data) > MAX_PREDICTED_BYTES:
                    self.undecodable_streams += 1      # pure-Python predictors: bounded time
                    return None
                if pred >= 10:
                    data = _png_unpredict(data, int(p.get("Colors", 1)), int(p.get("BitsPerComponent", 8)),
                                          int(p.get("Columns", 1)))
                elif pred == 2 and int(p.get("BitsPerComponent", 8)) == 8:
                    data = _tiff_unpredict(data, int(p.get("Colors", 1)), int(p.get("Columns", 1)))
        self.decoded_total += len(data)
        if self.decoded_total > MAX_DECODED_TOTAL:
            raise DocumentError("doc.too_large")
        return data


# --------------------------------------------------------------------------- text strings and glyph names

_PDFDOC = {0x18: 0x02D8, 0x19: 0x02C7, 0x1A: 0x02C6, 0x1B: 0x02D9, 0x1C: 0x02DD, 0x1D: 0x02DB,
           0x1E: 0x02DA, 0x1F: 0x02DC, 0x80: 0x2022, 0x81: 0x2020, 0x82: 0x2021, 0x83: 0x2026,
           0x84: 0x2014, 0x85: 0x2013, 0x86: 0x0192, 0x87: 0x2044, 0x88: 0x2039, 0x89: 0x203A,
           0x8A: 0x2212, 0x8B: 0x2030, 0x8C: 0x201E, 0x8D: 0x201C, 0x8E: 0x201D, 0x8F: 0x2018,
           0x90: 0x2019, 0x91: 0x201A, 0x92: 0x2122, 0x93: 0xFB01, 0x94: 0xFB02, 0x95: 0x0141,
           0x96: 0x0152, 0x97: 0x0160, 0x98: 0x0178, 0x99: 0x017D, 0x9A: 0x0131, 0x9B: 0x0142,
           0x9C: 0x0153, 0x9D: 0x0161, 0x9E: 0x017E, 0xA0: 0x20AC}


def text_string(value) -> str:
    """Decode a PDF text string (UTF-16BE, UTF-8 with BOM, or PDFDocEncoding)."""
    if not isinstance(value, (bytes, bytearray)):
        return str(value) if value is not None else ""
    b = bytes(value)
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", errors="replace")
    if b.startswith(b"\xef\xbb\xbf"):
        return b[3:].decode("utf-8", errors="replace")
    return "".join(chr(_PDFDOC.get(c, c)) for c in b)


def _build_glyph_names() -> Dict[str, str]:
    names: Dict[str, str] = {}
    ascii_names = ("space exclam quotedbl numbersign dollar percent ampersand quotesingle parenleft "
                   "parenright asterisk plus comma hyphen period slash zero one two three four five six "
                   "seven eight nine colon semicolon less equal greater question at").split()
    for i, n in enumerate(ascii_names):
        names[n] = chr(0x20 + i)
    for c in range(26):
        names[chr(65 + c)] = chr(65 + c)
        names[chr(97 + c)] = chr(97 + c)
    for n, cp in (("bracketleft", 0x5B), ("backslash", 0x5C), ("bracketright", 0x5D), ("asciicircum", 0x5E),
                  ("underscore", 0x5F), ("grave", 0x60), ("braceleft", 0x7B), ("bar", 0x7C),
                  ("braceright", 0x7D), ("asciitilde", 0x7E), ("quoteleft", 0x2018), ("quoteright", 0x2019),
                  ("exclamdown", 0xA1), ("cent", 0xA2), ("sterling", 0xA3), ("currency", 0xA4), ("yen", 0xA5),
                  ("brokenbar", 0xA6), ("section", 0xA7), ("dieresis", 0xA8), ("copyright", 0xA9),
                  ("ordfeminine", 0xAA), ("guillemotleft", 0xAB), ("guillemetleft", 0xAB), ("logicalnot", 0xAC),
                  ("registered", 0xAE), ("macron", 0xAF), ("degree", 0xB0), ("plusminus", 0xB1),
                  ("twosuperior", 0xB2), ("threesuperior", 0xB3), ("acute", 0xB4), ("mu", 0xB5),
                  ("paragraph", 0xB6), ("periodcentered", 0xB7), ("cedilla", 0xB8), ("onesuperior", 0xB9),
                  ("ordmasculine", 0xBA), ("guillemotright", 0xBB), ("guillemetright", 0xBB),
                  ("onequarter", 0xBC), ("onehalf", 0xBD), ("threequarters", 0xBE), ("questiondown", 0xBF),
                  ("AE", 0xC6), ("Eth", 0xD0), ("multiply", 0xD7), ("Oslash", 0xD8), ("Thorn", 0xDE),
                  ("germandbls", 0xDF), ("ae", 0xE6), ("eth", 0xF0), ("divide", 0xF7), ("oslash", 0xF8),
                  ("thorn", 0xFE), ("dotlessi", 0x131), ("Lslash", 0x141), ("lslash", 0x142), ("OE", 0x152),
                  ("oe", 0x153), ("florin", 0x192), ("circumflex", 0x2C6), ("caron", 0x2C7), ("breve", 0x2D8),
                  ("dotaccent", 0x2D9), ("ring", 0x2DA), ("ogonek", 0x2DB), ("tilde", 0x2DC),
                  ("hungarumlaut", 0x2DD), ("endash", 0x2013), ("emdash", 0x2014), ("quotesinglbase", 0x201A),
                  ("quotedblleft", 0x201C), ("quotedblright", 0x201D), ("quotedblbase", 0x201E),
                  ("dagger", 0x2020), ("daggerdbl", 0x2021), ("bullet", 0x2022), ("ellipsis", 0x2026),
                  ("perthousand", 0x2030), ("guilsinglleft", 0x2039), ("guilsinglright", 0x203A),
                  ("fraction", 0x2044), ("Euro", 0x20AC), ("trademark", 0x2122), ("minus", 0x2212),
                  ("nbspace", 0xA0), ("nonbreakingspace", 0xA0), ("sfthyphen", 0xAD), ("softhyphen", 0xAD),
                  ("fi", 0xFB01), ("fl", 0xFB02), ("ff", 0xFB00), ("ffi", 0xFB03), ("ffl", 0xFB04),
                  ("Ydieresis", 0x178), ("ydieresis", 0xFF), ("Scaron", 0x160), ("scaron", 0x161),
                  ("Zcaron", 0x17D), ("zcaron", 0x17E), ("lozenge", 0x25CA), ("notequal", 0x2260),
                  ("lessequal", 0x2264), ("greaterequal", 0x2265), ("infinity", 0x221E),
                  ("periodcentered", 0xB7), ("middot", 0xB7), ("uni00A0", 0xA0)):
        names[n] = chr(cp)
    accents = {"ACUTE": "acute", "GRAVE": "grave", "CIRCUMFLEX": "circumflex", "DIAERESIS": "dieresis",
               "TILDE": "tilde", "RING ABOVE": "ring", "CEDILLA": "cedilla", "CARON": "caron",
               "MACRON": "macron", "BREVE": "breve", "OGONEK": "ogonek", "DOT ABOVE": "dotaccent",
               "DOUBLE ACUTE": "hungarumlaut", "STROKE": "slash", "COMMA BELOW": "commaaccent"}
    for cp in range(0xC0, 0x250):
        try:
            uname = ud.name(chr(cp))
        except ValueError:
            continue
        m = re.match(r"LATIN (SMALL|CAPITAL) LETTER ([A-Z]) WITH (.+)$", uname)
        if m and m.group(3) in accents:
            base = m.group(2) if m.group(1) == "CAPITAL" else m.group(2).lower()
            names.setdefault(base + accents[m.group(3)], chr(cp))
    return names


GLYPHS = _build_glyph_names()
LIGATURES = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl", 0xFB05: "st", 0xFB06: "st"}


def glyph_to_text(name: str) -> Optional[str]:
    if name in GLYPHS:
        return GLYPHS[name]
    base = name.split(".", 1)[0]
    if base in GLYPHS:
        return GLYPHS[base]
    if "_" in base:
        parts = [glyph_to_text(p) for p in base.split("_")]
        return "".join(parts) if all(parts) else None
    m = re.fullmatch(r"uni((?:[0-9A-F]{4})+)", base)
    if m:
        h = m.group(1)
        try:
            return bytes.fromhex(h).decode("utf-16-be")
        except UnicodeDecodeError:
            return None
    m = re.fullmatch(r"u([0-9A-F]{4,6})", base)
    if m:
        cp = int(m.group(1), 16)
        return chr(cp) if cp <= 0x10FFFF and not 0xD800 <= cp <= 0xDFFF else None
    return None


_STANDARD_HIGH = {0xA1: "exclamdown", 0xA2: "cent", 0xA3: "sterling", 0xA4: "fraction", 0xA5: "yen",
                  0xA6: "florin", 0xA7: "section", 0xA8: "currency", 0xA9: "quotesingle",
                  0xAA: "quotedblleft", 0xAB: "guillemotleft", 0xAC: "guilsinglleft", 0xAD: "guilsinglright",
                  0xAE: "fi", 0xAF: "fl", 0xB1: "endash", 0xB2: "dagger", 0xB3: "daggerdbl",
                  0xB4: "periodcentered", 0xB6: "paragraph", 0xB7: "bullet", 0xB8: "quotesinglbase",
                  0xB9: "quotedblbase", 0xBA: "quotedblright", 0xBB: "guillemotright", 0xBC: "ellipsis",
                  0xBD: "perthousand", 0xBF: "questiondown", 0xC1: "grave", 0xC2: "acute", 0xC3: "circumflex",
                  0xC4: "tilde", 0xC5: "macron", 0xC6: "breve", 0xC7: "dotaccent", 0xC8: "dieresis",
                  0xCA: "ring", 0xCB: "cedilla", 0xCD: "hungarumlaut", 0xCE: "ogonek", 0xCF: "caron",
                  0xD0: "emdash", 0xE1: "AE", 0xE3: "ordfeminine", 0xE8: "Lslash", 0xE9: "Oslash",
                  0xEA: "OE", 0xEB: "ordmasculine", 0xF1: "ae", 0xF5: "dotlessi", 0xF8: "lslash",
                  0xF9: "oslash", 0xFA: "oe", 0xFB: "germandbls"}


def _base_encoding(name: str) -> List[Optional[str]]:
    if name == "WinAnsiEncoding":
        table = []
        for c in range(256):
            try:
                table.append(bytes([c]).decode("cp1252") if c >= 0x20 else None)
            except UnicodeDecodeError:
                table.append(None)
        return table
    if name == "MacRomanEncoding":
        return [bytes([c]).decode("mac_roman") if c >= 0x20 else None for c in range(256)]
    if name == "PDFDocEncoding":
        return [chr(_PDFDOC.get(c, c)) if c >= 0x20 else None for c in range(256)]
    table: List[Optional[str]] = [chr(c) if 0x20 <= c <= 0x7E else None for c in range(256)]
    table[0x27] = chr(0x2019)
    table[0x60] = chr(0x2018)
    for c, n in _STANDARD_HIGH.items():
        table[c] = GLYPHS.get(n)
    return table


# --------------------------------------------------------------------------- CMaps and fonts

def _cmap_tokens(data: bytes):
    lex = _Lexer(data)
    while True:
        k, v = lex.token()
        if k is None:
            return
        if k == "[":
            items = []
            while True:
                k2, v2 = lex.token()
                if k2 is None or k2 == "]":
                    break
                items.append(v2)
            yield "array", items
        else:
            yield k, v


def _utf16(b: bytes) -> str:
    if len(b) % 2:
        return b.decode("latin-1")
    return b.decode("utf-16-be", errors="ignore")


class _CMap:
    def __init__(self):
        self.codespace: List[Tuple[int, bytes, bytes]] = []
        self.to_unicode: Dict[Tuple[int, int], str] = {}
        self.to_cid: Dict[Tuple[int, int], int] = {}
        self.cid_ranges: List[Tuple[int, int, int, int]] = []    # (nbytes, lo, hi, cid)

    def parse(self, data: bytes) -> "_CMap":
        toks = list(_cmap_tokens(data))
        i = 0
        n = len(toks)
        while i < n:
            k, v = toks[i]
            i += 1
            if k != "kw":
                continue
            if v == "begincodespacerange":
                while i + 1 < n and toks[i][0] == "str":
                    lo, hi = toks[i][1], toks[i + 1][1]
                    if isinstance(hi, bytes) and len(lo) == len(hi) and 1 <= len(lo) <= 4:
                        self.codespace.append((len(lo), lo, hi))
                    i += 2
            elif v == "beginbfchar":
                while i + 1 < n and toks[i][0] == "str":
                    src, dst = toks[i][1], toks[i + 1][1]
                    if isinstance(dst, bytes):
                        self.to_unicode[(len(src), int.from_bytes(src, "big"))] = _utf16(dst)
                    elif toks[i + 1][0] == "name":
                        t = glyph_to_text(dst)
                        if t:
                            self.to_unicode[(len(src), int.from_bytes(src, "big"))] = t
                    i += 2
            elif v == "beginbfrange":
                while i + 2 < n and toks[i][0] == "str" and toks[i + 1][0] == "str":
                    lo, hi, dst = toks[i][1], toks[i + 1][1], toks[i + 2]
                    i += 3
                    a, b = int.from_bytes(lo, "big"), int.from_bytes(hi, "big")
                    if b < a or b - a > MAX_CMAP_RANGE or len(self.to_unicode) > MAX_CMAP_ENTRIES:
                        continue
                    nb = len(lo)
                    if dst[0] == "array":
                        for off, d in enumerate(dst[1][:b - a + 1]):
                            if isinstance(d, bytes):
                                self.to_unicode[(nb, a + off)] = _utf16(d)
                    elif dst[0] == "str":
                        d = dst[1]
                        if len(d) >= 2 and len(d) % 2 == 0:
                            head, last = d[:-2], int.from_bytes(d[-2:], "big")
                            for off in range(b - a + 1):
                                self.to_unicode[(nb, a + off)] = _utf16(head + ((last + off) & 0xFFFF).to_bytes(2, "big"))
                        elif len(d) == 1:
                            for off in range(b - a + 1):
                                self.to_unicode[(nb, a + off)] = chr((d[0] + off) & 0xFF)
            elif v == "begincidrange":
                while i + 2 < n and toks[i][0] == "str" and toks[i + 1][0] == "str" and toks[i + 2][0] == "num":
                    lo, hi, cid = toks[i][1], toks[i + 1][1], toks[i + 2][1]
                    i += 3
                    self.cid_ranges.append((len(lo), int.from_bytes(lo, "big"), int.from_bytes(hi, "big"), int(cid)))
            elif v == "begincidchar":
                while i + 1 < n and toks[i][0] == "str" and toks[i + 1][0] == "num":
                    src, cid = toks[i][1], toks[i + 1][1]
                    self.to_cid[(len(src), int.from_bytes(src, "big"))] = int(cid)
                    i += 2
        return self

    def split(self, data: bytes, default: int) -> List[Tuple[int, int]]:
        """Split a byte string into (nbytes, code) using the codespace ranges."""
        out = []
        i = 0
        spaces = self.codespace
        while i < len(data):
            taken = 0
            for nb, lo, hi in spaces:
                chunk = data[i:i + nb]
                if len(chunk) == nb and all(lo[j] <= chunk[j] <= hi[j] for j in range(nb)):
                    taken = nb
                    break
            if not taken:
                taken = min(default, len(data) - i)
            out.append((taken, int.from_bytes(data[i:i + taken], "big")))
            i += taken
        return out

    def cid(self, nb: int, code: int) -> int:
        if (nb, code) in self.to_cid:
            return self.to_cid[(nb, code)]
        for rnb, lo, hi, cid in self.cid_ranges:
            if rnb == nb and lo <= code <= hi:
                return cid + code - lo
        return code


class _Font:
    def __init__(self, doc: _Doc, fd: dict):
        get = doc.get
        self.subtype = get(fd.get("Subtype"))
        self.composite = self.subtype == "Type0"
        self.to_unicode: Optional[_CMap] = None
        self.encoding: List[Optional[str]] = []
        self.ucs2 = False
        self.code_bytes = 1
        self.cmap = _CMap()
        self.widths: Dict[int, float] = {}
        self.default_width = 0.0
        self.scale = 0.001
        self.ligatures = 0
        self.compat_forms = 0
        self.guessed = False
        self.used = False
        tu = get(fd.get("ToUnicode"))
        if isinstance(tu, Stream):
            raw = doc.decode(tu)
            if raw:
                self.to_unicode = _CMap().parse(raw)
        if self.composite:
            enc = get(fd.get("Encoding"))
            self.code_bytes = 2
            if isinstance(enc, Stream):
                raw = doc.decode(enc)
                if raw:
                    self.cmap.parse(raw)
            elif isinstance(enc, str):
                self.ucs2 = "UCS2" in enc or "UTF16" in enc
            identity = isinstance(enc, str) and enc.startswith("Identity")
            if not identity and not self.cmap.codespace and self.to_unicode and self.to_unicode.codespace:
                self.cmap.codespace = list(self.to_unicode.codespace)
            desc = get((get(fd.get("DescendantFonts")) or [None])[0])
            if isinstance(desc, dict):
                self.default_width = float(get(desc.get("DW")) or 1000)
                w = get(desc.get("W")) or []
                i = 0
                while i < len(w) and len(self.widths) < 200_000:
                    first = get(w[i])
                    nxt = get(w[i + 1]) if i + 1 < len(w) else None
                    if isinstance(nxt, list):
                        for j, val in enumerate(nxt):
                            val = get(val)
                            if isinstance(val, (int, float)):
                                self.widths[int(first) + j] = float(val)
                        i += 2
                    elif i + 2 < len(w):
                        last, val = get(w[i + 1]), get(w[i + 2])
                        if isinstance(first, (int, float)) and isinstance(last, (int, float)) and \
                                isinstance(val, (int, float)) and 0 <= last - first <= MAX_CMAP_RANGE:
                            for c in range(int(first), int(last) + 1):
                                self.widths[c] = float(val)
                        i += 3
                    else:
                        break
            else:
                self.default_width = 1000.0
        else:
            enc = get(fd.get("Encoding"))
            base = "StandardEncoding"
            diffs = []
            if isinstance(enc, str):
                base = enc
            elif isinstance(enc, dict):
                base = get(enc.get("BaseEncoding")) or base
                diffs = get(enc.get("Differences")) or []
            basefont = str(get(fd.get("BaseFont")) or "")
            symbolic = any(s in basefont for s in ("Symbol", "Dingbats"))
            descriptor = get(fd.get("FontDescriptor"))
            embedded = isinstance(descriptor, dict) and any(
                k in descriptor for k in ("FontFile", "FontFile2", "FontFile3"))
            flags = get(descriptor.get("Flags")) if isinstance(descriptor, dict) else None
            flagged_symbolic = isinstance(flags, int) and bool(flags & 4) and not flags & 32
            builtin = None
            if not isinstance(enc, str) and not (isinstance(enc, dict) and enc.get("BaseEncoding")) and \
                    isinstance(descriptor, dict):
                builtin = _type1_builtin_encoding(doc, get(descriptor.get("FontFile")))
            self.guessed = self.to_unicode is None and self.subtype != "Type3" and builtin is None and (
                (enc is None and embedded) or (flagged_symbolic and not diffs and embedded))
            if builtin is not None:
                self.encoding = builtin
            else:
                self.encoding = [None] * 256 if symbolic and not isinstance(enc, (str, dict)) else _base_encoding(str(base))
            code = 0
            for item in diffs:
                item = get(item)
                if isinstance(item, (int, float)):
                    code = int(item)
                elif isinstance(item, str) and 0 <= code < 256:
                    text = glyph_to_text(item)
                    if text is None and self.subtype == "Type3" and self.to_unicode is None:
                        text = _numbered_glyph(item)
                        if text:
                            self.guessed = True
                    self.encoding[code] = text
                    code += 1
            first = get(fd.get("FirstChar"))
            widths = get(fd.get("Widths"))
            if isinstance(first, (int, float)) and isinstance(widths, list):
                for j, val in enumerate(widths[:256]):
                    val = get(val)
                    if isinstance(val, (int, float)):
                        self.widths[int(first) + j] = float(val)
            missing = get(descriptor.get("MissingWidth")) if isinstance(descriptor, dict) else None
            self.default_width = float(missing) if isinstance(missing, (int, float)) and missing else (
                0.0 if self.widths else 500.0)
            if self.subtype == "Type3":
                matrix = get(fd.get("FontMatrix"))
                if isinstance(matrix, list) and matrix and isinstance(get(matrix[0]), (int, float)):
                    self.scale = float(get(matrix[0]))

    def glyphs(self, data: bytes) -> List[Tuple[Optional[str], float, bool]]:
        """(text or None, advance in text space units per unit font size, is single-byte 32)."""
        out = []
        if self.composite:
            spaces = self.cmap if self.cmap.codespace else None
            codes = spaces.split(data, 2) if spaces else [(min(2, len(data) - i), int.from_bytes(data[i:i + 2], "big"))
                                                            for i in range(0, len(data), 2)]
        else:
            codes = [(1, c) for c in data]
        tu = self.to_unicode
        if codes:
            self.used = True
        for nb, code in codes:
            text = tu.to_unicode.get((nb, code)) if tu else None
            if text is None and tu:
                for other in (1, 2, 3, 4):
                    if other != nb:
                        text = tu.to_unicode.get((other, code))
                        if text is not None:
                            break
            if text is None:
                if self.composite:
                    if self.ucs2:
                        text = code.to_bytes(nb, "big").decode("utf-16-be", errors="ignore") or None
                elif code < len(self.encoding):
                    text = self.encoding[code]
            cid = self.cmap.cid(nb, code) if self.composite else code
            width = self.widths.get(cid, self.default_width) * self.scale
            if text:
                text = text.replace("\x00", "")
                if any(0xFB00 <= ord(ch) <= 0xFB06 for ch in text):
                    self.ligatures += 1
                    text = "".join(LIGATURES.get(ord(ch), ch) for ch in text)
                if any(_compatibility_form(ch) for ch in text):
                    self.compat_forms += 1
                    text = "".join(_ordinary_form(ch) if _compatibility_form(ch) else ch
                                   for ch in text)
            out.append((text if text else None, width, nb == 1 and code == 32))
        return out


# CJK radical -> equivalent unified ideograph (Unicode property Equivalent_Unified_Ideograph,
# U+2E80..U+2FDF). Fonts often map ordinary characters to radicals, which are symbols and so split words.
_RADICALS = {int(a, 16): chr(int(b, 16)) for a, b in (pair.split(":") for pair in (
    "2E81:5382 2E82:4E5B 2E83:4E5A 2E84:4E59 2E85:4EBB 2E86:5182 2E87:20628 2E88:5200 2E89:5202 "
    "2E8A:535C 2E8B:353E 2E8C:5C0F 2E8D:5C0F 2E8E:5140 2E8F:5C23 2E90:5C22 2E91:21BC2 2E92:5DF3 "
    "2E93:5E7A 2E94:5F51 2E95:5F50 2E96:5FC4 2E97:5FC3 2E98:624C 2E99:6535 2E9B:65E1 2E9C:65E5 "
    "2E9D:6708 2E9E:6B7A 2E9F:6BCD 2EA0:6C11 2EA1:6C35 2EA2:6C3A 2EA3:706C 2EA4:722B 2EA5:722B "
    "2EA6:4E2C 2EA7:725B 2EA8:72AD 2EA9:738B 2EAA:24D14 2EAB:76EE 2EAC:793A 2EAD:793B 2EAE:25AD7 "
    "2EAF:7CF9 2EB0:7E9F 2EB1:7F53 2EB2:7F52 2EB3:34C1 2EB4:5197 2EB5:2626B 2EB6:7F8A 2EB7:2634C "
    "2EB8:2634B 2EB9:8002 2EBA:8080 2EBB:807F 2EBC:8089 2EBD:26951 2EBE:8279 2EBF:8279 2EC0:8279 "
    "2EC1:864E 2EC2:8864 2EC3:8980 2EC4:897F 2EC5:89C1 2EC6:89D2 2EC7:278B2 2EC8:8BA0 2EC9:8D1D "
    "2ECA:27FB7 2ECB:8F66 2ECC:8FB6 2ECD:8FB6 2ECE:8FB6 2ECF:9091 2ED0:9485 2ED1:9577 2ED2:9578 "
    "2ED3:957F 2ED4:95E8 2ED5:28E0F 2ED6:961D 2ED7:96E8 2ED8:9752 2ED9:97E6 2EDA:9875 2EDB:98CE "
    "2EDC:98DE 2EDD:98DF 2EDE:2967F 2EDF:98E0 2EE0:9963 2EE1:29810 2EE2:9A6C 2EE3:9AA8 2EE4:9B3C "
    "2EE5:9C7C 2EE6:9E1F 2EE7:5364 2EE8:9EA6 2EE9:9EC4 2EEA:9EFE 2EEB:6589 2EEC:9F50 2EED:6B6F "
    "2EEE:9F7F 2EEF:7ADC 2EF0:9F99 2EF1:9F9C 2EF2:4E80 2EF3:9F9F 2F00:4E00 2F01:4E28 2F02:4E36 "
    "2F03:4E3F 2F04:4E59 2F05:4E85 2F06:4E8C 2F07:4EA0 2F08:4EBA 2F09:513F 2F0A:5165 2F0B:516B "
    "2F0C:5182 2F0D:5196 2F0E:51AB 2F0F:51E0 2F10:51F5 2F11:5200 2F12:529B 2F13:52F9 2F14:5315 "
    "2F15:531A 2F16:5338 2F17:5341 2F18:535C 2F19:5369 2F1A:5382 2F1B:53B6 2F1C:53C8 2F1D:53E3 "
    "2F1E:56D7 2F1F:571F 2F20:58EB 2F21:5902 2F22:590A 2F23:5915 2F24:5927 2F25:5973 2F26:5B50 "
    "2F27:5B80 2F28:5BF8 2F29:5C0F 2F2A:5C22 2F2B:5C38 2F2C:5C6E 2F2D:5C71 2F2E:5DDB 2F2F:5DE5 "
    "2F30:5DF1 2F31:5DFE 2F32:5E72 2F33:5E7A 2F34:5E7F 2F35:5EF4 2F36:5EFE 2F37:5F0B 2F38:5F13 "
    "2F39:5F50 2F3A:5F61 2F3B:5F73 2F3C:5FC3 2F3D:6208 2F3E:6236 2F3F:624B 2F40:652F 2F41:6534 "
    "2F42:6587 2F43:6597 2F44:65A4 2F45:65B9 2F46:65E0 2F47:65E5 2F48:66F0 2F49:6708 2F4A:6728 "
    "2F4B:6B20 2F4C:6B62 2F4D:6B79 2F4E:6BB3 2F4F:6BCB 2F50:6BD4 2F51:6BDB 2F52:6C0F 2F53:6C14 "
    "2F54:6C34 2F55:706B 2F56:722A 2F57:7236 2F58:723B 2F59:723F 2F5A:7247 2F5B:7259 2F5C:725B "
    "2F5D:72AC 2F5E:7384 2F5F:7389 2F60:74DC 2F61:74E6 2F62:7518 2F63:751F 2F64:7528 2F65:7530 "
    "2F66:758B 2F67:7592 2F68:7676 2F69:767D 2F6A:76AE 2F6B:76BF 2F6C:76EE 2F6D:77DB 2F6E:77E2 "
    "2F6F:77F3 2F70:793A 2F71:79B8 2F72:79BE 2F73:7A74 2F74:7ACB 2F75:7AF9 2F76:7C73 2F77:7CF8 "
    "2F78:7F36 2F79:7F51 2F7A:7F8A 2F7B:7FBD 2F7C:8001 2F7D:800C 2F7E:8012 2F7F:8033 2F80:807F "
    "2F81:8089 2F82:81E3 2F83:81EA 2F84:81F3 2F85:81FC 2F86:820C 2F87:821B 2F88:821F 2F89:826E "
    "2F8A:8272 2F8B:8278 2F8C:864D 2F8D:866B 2F8E:8840 2F8F:884C 2F90:8863 2F91:897E 2F92:898B "
    "2F93:89D2 2F94:8A00 2F95:8C37 2F96:8C46 2F97:8C55 2F98:8C78 2F99:8C9D 2F9A:8D64 2F9B:8D70 "
    "2F9C:8DB3 2F9D:8EAB 2F9E:8ECA 2F9F:8F9B 2FA0:8FB0 2FA1:8FB5 2FA2:9091 2FA3:9149 2FA4:91C6 "
    "2FA5:91CC 2FA6:91D1 2FA7:9577 2FA8:9580 2FA9:961C 2FAA:96B6 2FAB:96B9 2FAC:96E8 2FAD:9751 "
    "2FAE:975E 2FAF:9762 2FB0:9769 2FB1:97CB 2FB2:97ED 2FB3:97F3 2FB4:9801 2FB5:98A8 2FB6:98DB "
    "2FB7:98DF 2FB8:9996 2FB9:9999 2FBA:99AC 2FBB:9AA8 2FBC:9AD8 2FBD:9ADF 2FBE:9B25 2FBF:9B2F "
    "2FC0:9B32 2FC1:9B3C 2FC2:9B5A 2FC3:9CE5 2FC4:9E75 2FC5:9E7F 2FC6:9EA5 2FC7:9EBB 2FC8:9EC3 "
    "2FC9:9ECD 2FCA:9ED1 2FCB:9EF9 2FCC:9EFD 2FCD:9F0E 2FCE:9F13 2FCF:9F20 2FD0:9F3B 2FD1:9F4A "
    "2FD2:9F52 2FD3:9F8D 2FD4:9F9C 2FD5:9FA0 "
    ).split())}


_T1_ENCODING_ENTRY = re.compile(rb"dup[\x00\t\n\x0c\r ]+(\d{1,3})[\x00\t\n\x0c\r ]*/([^\x00\t\n\x0c\r /\[\]{}()<>%]+)[\x00\t\n\x0c\r ]+put")


def _type1_builtin_encoding(doc, font_file) -> Optional[List[Optional[str]]]:
    """The /Encoding array in the clear-text part of an embedded Type 1 font program."""
    if not isinstance(font_file, Stream):
        return None
    raw = doc.decode(font_file)
    if not raw:
        return None
    length1 = font_file.dict.get("Length1")
    clear = raw[:int(length1)] if isinstance(length1, int) and 0 < length1 <= len(raw) else raw[:200_000]
    at = clear.find(b"/Encoding")
    if at < 0 or b"StandardEncoding" in clear[at:at + 40]:
        return None
    entries = _T1_ENCODING_ENTRY.findall(clear, at)
    if not entries:
        return None
    table: List[Optional[str]] = [None] * 256
    for code, name in entries:
        c = int(code)
        if c < 256:
            table[c] = glyph_to_text(name.decode("latin-1"))
    return table


_NUMBERED_GLYPH = re.compile(r"[A-Za-z]{1,2}(\d{1,3})")
_TEX_OT1 = {11: "ff", 12: "fi", 13: "fl", 14: "ffi", 15: "ffl", 34: "\u201d", 60: "\u00a1", 62: "\u00bf",
            92: "\u201c", 123: "\u2013", 124: "\u2014"}


def _numbered_glyph(name: str) -> Optional[str]:
    """Bitmap (Type3) fonts made by TeX tools name glyphs after their code ("a67" for code 67).
    The code is read as TeX text encoding: a guess, reported as such."""
    m = _NUMBERED_GLYPH.fullmatch(name)
    if not m:
        return None
    n = int(m.group(1))
    if n in _TEX_OT1:
        return _TEX_OT1[n]
    return chr(n) if 33 <= n <= 126 else None


def _compatibility_form(ch: str) -> bool:
    """CJK radicals and Arabic presentation forms that font mappings use for ordinary letters."""
    o = ord(ch)
    return o in _RADICALS or ((0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFE) and ud.normalize("NFKC", ch) != ch)


def _ordinary_form(ch: str) -> str:
    return _RADICALS.get(ord(ch)) or ud.normalize("NFKC", ch)


_RTL = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefe\U00010800-\U00010fff\U0001e800-\U0001efff]")


def _has_rtl(text: str) -> bool:
    return _RTL.search(text) is not None


# --------------------------------------------------------------------------- content interpretation

def _mul(m1, m2):
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + b1 * c2, a1 * b2 + b1 * d2, c1 * a2 + d1 * c2, c1 * b2 + d1 * d2,
            e1 * a2 + f1 * c2 + e2, e1 * b2 + f1 * d2 + f2)


IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
HIDDEN_KINDS = ("invisible", "white", "tiny", "offpage")


class _State:
    __slots__ = ("ctm", "font", "fs", "tc", "tw", "th", "tl", "rise", "render", "fill_space", "white",
                 "transparent")

    def __init__(self):
        self.ctm = IDENTITY
        self.font: Optional[_Font] = None
        self.fs = 0.0
        self.tc = self.tw = self.tl = self.rise = 0.0
        self.th = 1.0
        self.render = 0
        self.fill_space = 1
        self.white = False
        self.transparent = False

    def copy(self) -> "_State":
        s = _State()
        for k in self.__slots__:
            setattr(s, k, getattr(self, k))
        return s


def _nums(ops) -> List[float]:
    return [float(x) for x in ops if isinstance(x, (int, float))]


class _Interpreter:
    def __init__(self, doc: _Doc, builder: TextBuilder):
        self.doc = doc
        self.b = builder
        self.fonts: Dict[Any, _Font] = {}
        self.pen: Optional[Tuple[float, float]] = None
        self.ops = 0
        self.unmapped = 0
        self.images: Dict[str, int] = {}
        self.ink_end = -1
        self.runs: Dict[str, List[List[int]]] = {k: [] for k in HIDDEN_KINDS}
        self.box = None
        self.last_size = 0.0
        self.line_step: Optional[float] = None

    # ---- helpers
    def font(self, resources: dict, name) -> Optional[_Font]:
        get = self.doc.get
        fonts = get(resources.get("Font")) if isinstance(resources, dict) else None
        ref = fonts.get(name) if isinstance(fonts, dict) else None
        key = ref if isinstance(ref, Ref) else id(ref)
        if key in self.fonts:
            return self.fonts[key]
        fd = get(ref)
        f = _Font(self.doc, fd) if isinstance(fd, dict) else None
        self.fonts[key] = f
        return f

    def _sep(self, sep: str) -> None:
        tail = self.b.tail(2)
        if not tail:
            return
        if sep == "\n\n":
            if tail.endswith("\n\n"):
                return
            self.b.add("\n" if tail.endswith("\n") else "\n\n")
        elif sep == "\n":
            if not tail.endswith("\n"):
                self.b.add("\n")
        elif not tail[-1].isspace():
            self.b.add(" ")

    def page_break(self) -> None:
        self._sep("\n\n")
        self.pen = None

    def _mark(self, kind: str, start: int, end: int, prev_ink: int) -> None:
        """Extend the last run when only whitespace separates it from this glyph."""
        runs = self.runs[kind]
        if runs and runs[-1][1] == prev_ink:
            runs[-1][1] = end
        else:
            runs.append([start, end])

    def show(self, st: _State, tm: List[float], data: bytes) -> None:
        font = st.font
        if font is None or not isinstance(data, (bytes, bytearray)):
            return
        for text, w0, is_space in font.glyphs(bytes(data)):
            m = _mul(tm, st.ctm)
            x = st.rise * m[2] + m[4]
            y = st.rise * m[3] + m[5]
            size = abs(st.fs) * math.hypot(m[2], m[3])
            if text or self.pen is not None:
                ux, uy = m[0], m[1]
                norm = math.hypot(ux, uy) or 1.0
                ux, uy = ux / norm, uy / norm
                if self.pen is not None:
                    dx, dy = x - self.pen[0], y - self.pen[1]
                    along = dx * ux + dy * uy
                    perp = -dx * uy + dy * ux
                    ref = max(size, self.last_size, 0.01)
                    if abs(perp) > 0.5 * ref:
                        step = self.line_step
                        if abs(perp) > 1.9 * ref and (step is None or abs(perp) > 1.3 * step):
                            self._sep("\n\n")
                        else:
                            self._sep("\n")
                        if abs(perp) < 4 * ref:
                            self.line_step = abs(perp)
                    elif along > 0.2 * ref and (text is None or not text[0].isspace()):
                        self._sep(" ")
                    elif along < -2.5 * ref:
                        self._sep("\n")
            if text:
                prev_ink = self.ink_end
                start = self.b.pos
                self.b.add(text)
                end = self.b.pos
                if end > MAX_TEXT_CHARS:
                    raise DocumentError("doc.too_large")
                if not text.isspace():
                    if st.render in (3, 7) or st.transparent:
                        self._mark("invisible", start, end, prev_ink)
                    elif st.white and st.render in (0, 2, 4, 6):
                        self._mark("white", start, end, prev_ink)
                    if size < 1.0:
                        self._mark("tiny", start, end, prev_ink)
                    if self.box and not (self.box[0] - 1 <= x <= self.box[2] + 1 and
                                         self.box[1] - 1 <= y <= self.box[3] + 1):
                        self._mark("offpage", start, end, prev_ink)
                    self.ink_end = end
                self.last_size = size
            else:
                self.unmapped += 1
            tx = (w0 * st.fs + st.tc + (st.tw if is_space else 0.0)) * st.th
            tm[4] += tx * tm[0]
            tm[5] += tx * tm[1]
            if text or self.pen is not None:
                m2 = _mul(tm, st.ctm)
                self.pen = (st.rise * m2[2] + m2[4], st.rise * m2[3] + m2[5])

    def adjust(self, st: _State, tm: List[float], amount: float) -> None:
        tx = -amount / 1000.0 * st.fs * st.th
        tm[4] += tx * tm[0]
        tm[5] += tx * tm[1]

    # ---- content streams
    def run(self, data: bytes, resources: dict, st: _State, depth: int = 0, seen=()) -> None:
        lex = _Lexer(data)
        operands: List[Any] = []
        stack: List[_State] = []
        tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        tlm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        while True:
            try:
                ok, obj = lex.parse(refs=False)
            except DocumentError as exc:
                if exc.code in ("doc.too_large", "doc.too_complex"):
                    raise
                break
            if not ok:
                break
            if not isinstance(obj, Op):
                operands.append(obj)
                if len(operands) > 10_000:
                    operands = operands[-100:]
                continue
            self.ops += 1
            if self.ops > MAX_OPERATORS:
                raise DocumentError("doc.too_complex")
            op = str(obj)
            args = operands
            operands = []
            try:
                st, tm, tlm = self._op(op, args, st, tm, tlm, stack, resources, depth, seen, lex)
            except (TypeError, ValueError, IndexError, KeyError, AttributeError, OverflowError,
                    ZeroDivisionError) as exc:
                if isinstance(exc, DocumentError):
                    raise
                continue

    def _op(self, op, args, st, tm, tlm, stack, resources, depth, seen, lex):
        if True:
            if op == "BT":
                tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
                tlm = tm[:]
            elif op == "Tj" and args:
                self.show(st, tm, args[-1])
            elif op == "TJ" and args and isinstance(args[-1], list):
                for item in args[-1]:
                    if isinstance(item, (bytes, bytearray)):
                        self.show(st, tm, item)
                    elif isinstance(item, (int, float)):
                        self.adjust(st, tm, float(item))
            elif op in ("'", '"'):
                if op == '"' and len(args) >= 3:
                    st.tw, st.tc = float(args[-3]), float(args[-2])
                tlm = [tlm[0], tlm[1], tlm[2], tlm[3], tlm[4] - st.tl * tlm[2], tlm[5] - st.tl * tlm[3]]
                tm = tlm[:]
                if args:
                    self.show(st, tm, args[-1])
            elif op in ("Td", "TD"):
                n = _nums(args)
                if len(n) >= 2:
                    tx, ty = n[-2], n[-1]
                    if op == "TD":
                        st.tl = -ty
                    tlm = [tlm[0], tlm[1], tlm[2], tlm[3], tx * tlm[0] + ty * tlm[2] + tlm[4],
                           tx * tlm[1] + ty * tlm[3] + tlm[5]]
                    tm = tlm[:]
            elif op == "Tm":
                n = _nums(args)
                if len(n) >= 6:
                    tlm = n[-6:]
                    tm = tlm[:]
            elif op == "T*":
                tlm = [tlm[0], tlm[1], tlm[2], tlm[3], tlm[4] - st.tl * tlm[2], tlm[5] - st.tl * tlm[3]]
                tm = tlm[:]
            elif op == "Tf" and len(args) >= 2:
                st.font = self.font(resources, args[-2])
                st.fs = float(args[-1]) if isinstance(args[-1], (int, float)) else 0.0
            elif op == "Tc" and args:
                st.tc = float(args[-1]) if isinstance(args[-1], (int, float)) else 0.0
            elif op == "Tw" and args:
                st.tw = float(args[-1]) if isinstance(args[-1], (int, float)) else 0.0
            elif op == "Tz" and args:
                st.th = float(args[-1]) / 100.0 if isinstance(args[-1], (int, float)) else 1.0
            elif op == "TL" and args:
                st.tl = float(args[-1]) if isinstance(args[-1], (int, float)) else 0.0
            elif op == "Ts" and args:
                st.rise = float(args[-1]) if isinstance(args[-1], (int, float)) else 0.0
            elif op == "Tr" and args:
                st.render = int(args[-1]) if isinstance(args[-1], (int, float)) else 0
            elif op == "q":
                if len(stack) < 256:
                    stack.append(st.copy())
            elif op == "Q":
                if stack:
                    st = stack.pop()
            elif op == "cm":
                n = _nums(args)
                if len(n) >= 6:
                    st.ctm = _mul(tuple(n[-6:]), st.ctm)
            elif op in ("g", "rg", "k"):
                n = _nums(args)
                st.white = _is_white(n)
                st.fill_space = len(n)
            elif op == "cs" and args:
                st.fill_space = _components(self.doc, resources, args[-1])
                st.white = False
            elif op in ("sc", "scn"):
                n = _nums(args)
                st.white = len(n) == st.fill_space and _is_white(n)
            elif op == "Do" and args:
                self._xobject(resources, args[-1], st, depth, seen)
            elif op == "gs" and args:
                states = self.doc.get(resources.get("ExtGState")) if isinstance(resources, dict) else None
                gs = self.doc.get(states.get(args[-1])) if isinstance(states, dict) else None
                if isinstance(gs, dict):
                    ca = self.doc.get(gs.get("ca"))
                    if isinstance(ca, (int, float)):
                        st.transparent = ca < 0.05
            elif op == "BI":
                self._inline_image(lex)
                self.images["inline"] = self.images.get("inline", 0) + 1
        return st, tm, tlm

    def _inline_image(self, lex: _Lexer) -> None:
        data = lex.data
        m = re.compile(rb"ID[\x00\t\n\x0c\r ]").search(data, lex.pos)
        if not m:
            lex.pos = lex.end
            return
        e = re.compile(rb"[\x00\t\n\x0c\r ]EI(?=[\x00\t\n\x0c\r ]|$)").search(data, m.end())
        lex.pos = e.end() if e else lex.end

    def _xobject(self, resources: dict, name, st: _State, depth: int, seen) -> None:
        get = self.doc.get
        xobjs = get(resources.get("XObject")) if isinstance(resources, dict) else None
        ref = xobjs.get(name) if isinstance(xobjs, dict) else None
        xo = get(ref)
        if not isinstance(xo, Stream):
            return
        subtype = get(xo.dict.get("Subtype"))
        if subtype == "Image":
            key = ref if isinstance(ref, Ref) else id(xo)
            if key not in self.image_ids:
                self.image_ids.add(key)
            return
        if subtype != "Form" or depth >= MAX_FORM_DEPTH:
            return
        key = ref if isinstance(ref, Ref) else id(xo)
        if key in seen:
            return
        data = self.doc.decode(xo)
        if data is None:
            return
        child = st.copy()
        matrix = get(xo.dict.get("Matrix"))
        if isinstance(matrix, list) and len(matrix) == 6:
            n = [float(get(v)) if isinstance(get(v), (int, float)) else 0.0 for v in matrix]
            child.ctm = _mul(tuple(n), st.ctm)
        res = get(xo.dict.get("Resources"))
        self.run(data, res if isinstance(res, dict) else resources, child, depth + 1, seen + (key,))


def _is_white(n: List[float]) -> bool:
    if len(n) == 1:
        return n[0] >= 0.99
    if len(n) == 3:
        return all(v >= 0.99 for v in n)
    if len(n) == 4:
        return all(v <= 0.01 for v in n)
    return False


def _components(doc: _Doc, resources: dict, name) -> int:
    if name in ("DeviceGray", "CalGray", "G"):
        return 1
    if name in ("DeviceRGB", "CalRGB", "RGB", "Lab"):
        return 3
    if name in ("DeviceCMYK", "CMYK"):
        return 4
    spaces = doc.get(resources.get("ColorSpace")) if isinstance(resources, dict) else None
    cs = doc.get(spaces.get(name)) if isinstance(spaces, dict) else None
    if isinstance(cs, list) and cs:
        kind = doc.get(cs[0])
        if kind == "ICCBased" and len(cs) > 1:
            icc = doc.get(cs[1])
            if isinstance(icc, Stream):
                return int(doc.get(icc.dict.get("N")) or 0)
        if kind in ("CalRGB", "Lab"):
            return 3
        if kind == "CalGray":
            return 1
    return 0          # pattern, indexed, separation...: white not judged


# --------------------------------------------------------------------------- extraction

def _name_tree(doc: _Doc, node, out: List[Tuple[str, Any]], depth: int = 0, seen=None) -> None:
    seen = set() if seen is None else seen
    node = doc.get(node)
    if not isinstance(node, dict) or depth > 32 or id(node) in seen:
        return
    seen.add(id(node))
    names = doc.get(node.get("Names"))
    if isinstance(names, list):
        for i in range(0, len(names) - 1, 2):
            out.append((text_string(doc.get(names[i])), names[i + 1]))
    for kid in doc.get(node.get("Kids")) or []:
        _name_tree(doc, kid, out, depth + 1, seen)


def _direct_dicts(d: dict, depth: int = 0):
    """The dictionary and the dictionaries nested in it directly (not through references)."""
    yield d
    if depth > 16:
        return
    for v in d.values():
        if isinstance(v, dict):
            yield from _direct_dicts(v, depth + 1)
        elif isinstance(v, list):
            for item in v[:1000]:
                if isinstance(item, dict):
                    yield from _direct_dicts(item, depth + 1)


def _pages(doc: _Doc, root: dict) -> List[Tuple[dict, dict, Any]]:
    """(page dict, inherited resources, inherited box)."""
    out = []
    seen = set()

    def walk(node, res, box, depth):
        node_ref = node
        node = doc.get(node)
        if not isinstance(node, dict) or depth > 64:
            return
        key = node_ref if isinstance(node_ref, Ref) else id(node)
        if key in seen:
            return
        seen.add(key)
        r = doc.get(node.get("Resources"))
        res = r if isinstance(r, dict) else res
        b = doc.get(node.get("CropBox")) or doc.get(node.get("MediaBox"))
        box = b if isinstance(b, list) and len(b) == 4 else box
        kids = doc.get(node.get("Kids"))
        if isinstance(kids, list) and doc.get(node.get("Type")) != "Page":
            for kid in kids:
                walk(kid, res, box, depth + 1)
                if len(out) > MAX_PAGES:
                    raise DocumentError("doc.too_complex")
        else:
            out.append((node, res or {}, box))

    walk(root.get("Pages"), {}, None, 0)
    return out


def _xmp_fields(doc: _Doc, root: dict) -> List[MetadataField]:
    meta = doc.get(root.get("Metadata"))
    if not isinstance(meta, Stream):
        return []
    raw = doc.decode(meta)
    if not raw:
        return []
    start = raw.find(b"<x:xmpmeta")
    if start < 0:
        start = raw.find(b"<rdf:RDF")
    if start < 0:
        return []
    end_tag = b"</x:xmpmeta>" if raw.startswith(b"<x:xmpmeta", start) else b"</rdf:RDF>"
    end = raw.find(end_tag, start)
    if end < 0:
        return []
    try:
        tree = safe_xml(raw[start:end + len(end_tag)])
    except DocumentError:
        return []
    prefixes = {"http://purl.org/dc/elements/1.1/": "dc", "http://ns.adobe.com/xap/1.0/": "xmp",
                "http://ns.adobe.com/pdf/1.3/": "pdf", "http://ns.adobe.com/xap/1.0/mm/": "xmpMM",
                "http://ns.adobe.com/photoshop/1.0/": "photoshop", "http://ns.adobe.com/pdfx/1.3/": "pdfx",
                "http://ns.adobe.com/xap/1.0/rights/": "xmpRights", "http://www.aiim.org/pdfa/ns/id/": "pdfaid"}
    rdf = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"

    def qname(tag: str) -> str:
        if tag.startswith("{"):
            ns, local = tag[1:].split("}", 1)
            return f"{prefixes.get(ns, 'ns')}:{local}"
        return tag

    personal = {"dc:creator", "pdf:Author", "photoshop:AuthorsPosition", "xmpRights:Owner"}
    fields: List[MetadataField] = []
    for desc in tree.iter(rdf + "Description"):
        for k, v in desc.attrib.items():
            if not k.startswith(rdf) and v.strip():
                q = qname(k)
                fields.append(MetadataField("XMP", q, v.strip(), q in personal))
        for child in desc:
            q = qname(child.tag)
            values = [(li.text or "").strip() for li in child.iter(rdf + "li") if (li.text or "").strip()]
            value = "; ".join(values) if values else (child.text or "").strip()
            if value:
                fields.append(MetadataField("XMP", q, value, q in personal))
            if len(fields) > 500:
                return fields
    return fields


def extract_pdf(path) -> Extraction:
    try:
        if hasattr(path, "read"):
            data = path.read()
        else:
            with open(path, "rb") as f:
                data = f.read(MAX_CONTAINER_BYTES + 1)
    except OSError as exc:
        raise DocumentError("doc.read_failed", reason=exc.strerror or type(exc).__name__) from None
    if len(data) > MAX_CONTAINER_BYTES:
        raise DocumentError("doc.too_large")
    return extract_pdf_bytes(bytes(data))


def extract_pdf_bytes(data: bytes) -> Extraction:
    try:
        return _extract(data)
    except DocumentError:
        raise
    except (ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError,
            ZeroDivisionError, RecursionError, MemoryError):
        raise DocumentError("doc.malformed") from None


def _extract(data: bytes) -> Extraction:
    doc = _Doc(data)
    get = doc.get
    if doc.trailer.get("Encrypt") is not None:
        raise DocumentError("doc.pdf_encrypted")
    root = get(doc.trailer.get("Root"))
    if not isinstance(root, dict) or not isinstance(get(root.get("Pages")), dict):
        raise DocumentError("doc.pdf_invalid")

    builder = TextBuilder()
    interp = _Interpreter(doc, builder)
    pages = _pages(doc, root)
    builder.begin("body")
    for page, res, box in pages:
        if builder.pos:
            interp.page_break()
        nbox = [get(v) for v in box] if isinstance(box, list) else None
        interp.box = (min(nbox[0], nbox[2]), min(nbox[1], nbox[3]), max(nbox[0], nbox[2]),
                      max(nbox[1], nbox[3])) if nbox and all(isinstance(v, (int, float)) for v in nbox) else None
        contents = get(page.get("Contents"))
        streams = contents if isinstance(contents, list) else [contents]
        chunks = []
        for s in streams:
            s = get(s)
            if isinstance(s, Stream):
                raw = doc.decode(s)
                if raw is not None:
                    chunks.append(raw)
        if chunks:
            interp.run(b"\n".join(chunks), res, _State())
    builder.end()
    body_text = builder.text().strip()

    items: List[StructureItem] = []

    # Annotations: comments part.
    comment_spans, authors, kinds, attachments_annot = [], set(), {}, 0
    annots = []
    for page, _, _ in pages:
        for a in get(page.get("Annots")) or []:
            a = get(a)
            if isinstance(a, dict):
                annots.append(a)
    texts = []
    for a in annots:
        sub = str(get(a.get("Subtype")) or "?")
        if sub in ("Link", "Widget", "Popup"):
            continue
        kinds[sub] = kinds.get(sub, 0) + 1
        if sub == "FileAttachment":
            attachments_annot += 1
        contents = text_string(get(a.get("Contents"))).strip()
        if contents:
            texts.append(contents)
            author = text_string(get(a.get("T"))).strip()
            if author:
                authors.add(author)
    if texts:
        builder.begin("comments")
        for t in texts:
            start = builder.pos
            builder.add(t)
            comment_spans.append((start, builder.pos))
            builder.add("\n")
        builder.end()
    if kinds:
        items.append(StructureItem("doc.comment", sum(kinds.values()), tuple(comment_spans),
                                   details={"distinct_authors": len(authors), "by_type": dict(sorted(kinds.items()))},
                                   personal={"authors": sorted(authors)}, refs=(43,)))

    # Form fields: text_boxes part.
    acro = get(root.get("AcroForm"))
    field_spans, field_count, signatures = [], 0, 0
    values = []
    if isinstance(acro, dict):
        stack = list(get(acro.get("Fields")) or [])
        seen = set()
        while stack and field_count < 100_000:
            ref = stack.pop()
            f = get(ref)
            key = ref if isinstance(ref, Ref) else id(f)
            if not isinstance(f, dict) or key in seen:
                continue
            seen.add(key)
            kids = get(f.get("Kids"))
            if isinstance(kids, list):
                stack.extend(kids)
            ft = get(f.get("FT"))
            if ft == "Sig" and get(f.get("V")) is not None:
                signatures += 1
            elif "T" in f or "V" in f:
                field_count += 1
                v = get(f.get("V"))
                if isinstance(v, (bytes, bytearray)):
                    s = text_string(v).strip()
                    if s:
                        values.append(s)
    if values:
        builder.begin("text_boxes")
        for v in values:
            start = builder.pos
            builder.add(v)
            field_spans.append((start, builder.pos))
            builder.add("\n")
        builder.end()
    if field_count:
        items.append(StructureItem("doc.pdf_form_field", field_count, tuple(field_spans), refs=(43,)))

    text = builder.text()
    if not body_text and not text.strip():
        raise DocumentError("doc.pdf_no_text")

    # Visually hidden glyphs.
    for kind, refs in (("invisible", (44,)), ("white", (44, 49)), ("tiny", (49,)), ("offpage", (49,))):
        runs = interp.runs[kind]
        if runs:
            items.append(StructureItem(f"doc.pdf_{kind}_text", len(runs), tuple((s, e) for s, e in runs),
                                       refs=refs))
    if interp.unmapped:
        items.append(StructureItem("doc.pdf_unmapped_glyphs", interp.unmapped, refs=(60,)))

    # Object census: attachments, JavaScript, signatures, media, credentials.
    js = credentials = sig_dicts = 0
    attachments: Dict[str, int] = {}
    media: Dict[str, int] = dict(interp.images)
    linearized = False
    for num in list(doc.xref)[:MAX_OBJECTS]:
        try:
            obj = get(Ref((num, 0)))
        except DocumentError as exc:
            if exc.code in ("doc.too_large", "doc.too_complex"):
                raise
            continue
        d = obj.dict if isinstance(obj, Stream) else obj
        if not isinstance(d, dict):
            continue
        if "Linearized" in d:
            linearized = True
        for nested in _direct_dicts(d):
            if nested.get("S") == "JavaScript" or "JS" in nested:
                js += 1
            if nested.get("AFRelationship") == "C2PA_Manifest":
                credentials += 1
            if not isinstance(obj, Stream) and (nested.get("Type") == "Sig" or
                                                ("ByteRange" in nested and "Contents" in nested)):
                sig_dicts += 1
        if isinstance(obj, Stream) and get(d.get("Type")) == "EmbeddedFile":
            sub = get(d.get("Subtype"))
            kind = str(sub) if isinstance(sub, str) and sub else "?"
            attachments[kind] = attachments.get(kind, 0) + 1
            try:
                blob = doc.decode(obj)
            except DocumentError as exc:
                if exc.code in ("doc.too_large", "doc.too_complex"):
                    raise
                blob = None
            if blob and (b"c2pa" in blob or b"jumb" in blob):
                credentials += 1
        if isinstance(obj, Stream) and get(d.get("Subtype")) == "Image":
            filters = get(d.get("Filter"))
            filters = filters if isinstance(filters, list) else [filters]
            kind = "raster"
            for f in filters:
                f = get(f)
                if isinstance(f, str) and f in IMAGE_FILTERS:
                    kind = IMAGE_FILTERS[f]
            media[kind] = media.get(kind, 0) + 1
            if b"c2pa" in obj.raw or b"jumb" in obj.raw:
                credentials += 1
    signatures = max(signatures, sig_dicts)

    if attachments or attachments_annot:
        items.append(StructureItem("doc.pdf_attachment", max(sum(attachments.values()), attachments_annot),
                                   details={"types": dict(sorted(attachments.items()))} if attachments else {},
                                   refs=(43, 3)))
    if js:
        items.append(StructureItem("doc.pdf_javascript", js, refs=(43,)))
    oc = get(root.get("OCProperties"))
    if isinstance(oc, dict):
        groups = get(oc.get("OCGs")) or []
        default = get(oc.get("D"))
        off = get(default.get("OFF")) if isinstance(default, dict) else None
        items.append(StructureItem("doc.pdf_optional_content", len(groups) if isinstance(groups, list) else 1,
                                   details={"off_by_default": len(off) if isinstance(off, list) else 0},
                                   refs=(43,)))
    if signatures:
        items.append(StructureItem("doc.pdf_signature", signatures, details={"verified": False}, refs=(7,)))
    revisions = len(re.findall(rb"startxref", data)) - (1 if linearized else 0)
    if revisions > 1:
        items.append(StructureItem("doc.pdf_incremental_updates", revisions - 1,
                                   details={"revision_count": revisions}, refs=(52, 60)))

    # Metadata.
    metadata: List[MetadataField] = [MetadataField("file", "pdf_version", doc.version),
                                     MetadataField("file", "page_count", str(len(pages)))]
    info = get(doc.trailer.get("Info"))
    if isinstance(info, dict):
        for k, v in info.items():
            v = get(v)
            if isinstance(v, (bytes, bytearray)):
                value = text_string(v).strip()
            elif isinstance(v, str):
                value = str(v)
            else:
                continue
            if value:
                metadata.append(MetadataField("Info", str(k), value, k == "Author"))
    metadata.extend(_xmp_fields(doc, root))
    ai_fields = [m for m in metadata if mentions_ai(m.name, m.value)]
    if ai_fields:
        items.append(StructureItem("doc.ai_metadata_mention", len(ai_fields),
                                   details={"fields": [f"{m.source}:{m.name}" for m in ai_fields]},
                                   personal={"values": [m.value for m in ai_fields if m.value]},
                                   refs=(42,)))
    if media:
        items.append(StructureItem("doc.embedded_media", sum(media.values()),
                                   details={"by_type": dict(sorted(media.items()))}, refs=(3, 50)))
    if credentials:
        items.append(StructureItem("doc.media_credential_marker", credentials,
                                   details={"verified": False}, refs=(1, 50)))

    limitations = ["pdf_spacing_reconstructed", "pdf_reading_order_unverified", "pdf_headers_footers_in_body",
                   "pdf_visual_hiding_partial", "pdf_no_ocr", "macros_not_inspected"]
    if any(f.ligatures for f in interp.fonts.values() if f):
        limitations.append("pdf_ligatures_expanded")
    if any(f.compat_forms for f in interp.fonts.values() if f):
        limitations.append("pdf_compatibility_forms_normalized")
    if _has_rtl(text):
        limitations.append("pdf_rtl_visual_order")
    if any(f.guessed and f.used for f in interp.fonts.values() if f):
        limitations.append("pdf_font_encoding_guessed")
    if interp.unmapped or doc.undecodable_streams:
        limitations.append("pdf_text_incomplete")
    if attachments or attachments_annot:
        limitations.append("pdf_attachments_not_extracted")
    if signatures:
        limitations.append("pdf_signatures_not_verified")
    return Extraction("pdf", EXTRACTOR, text, tuple(builder.parts), tuple(items), tuple(metadata),
                      tuple(limitations))
