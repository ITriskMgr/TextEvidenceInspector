"""Builds small synthetic PDF files as bytes for the PDF extractor tests."""
import zlib
from typing import Dict, List, Optional, Union

Body = Union[bytes, tuple]       # dictionary bytes, or (dictionary bytes, stream bytes)


def _obj(num: int, body: Body) -> bytes:
    if isinstance(body, tuple):
        d, data = body
        d = d.rstrip()
        assert d.endswith(b">>")
        d = d[:-2] + b" /Length %d >>" % len(data)
        return b"%d 0 obj\n%s\nstream\n%s\nendstream\nendobj\n" % (num, d, data)
    return b"%d 0 obj\n%s\nendobj\n" % (num, body)


def flate(data: bytes) -> tuple:
    return b"<< /Filter /FlateDecode >>", zlib.compress(data)


def build(objects: Dict[int, Body], root: int = 1, info: Optional[int] = None,
          trailer_extra: bytes = b"", version: bytes = b"1.7") -> bytes:
    out = bytearray(b"%PDF-" + version + b"\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += _obj(num, objects[num])
    size = max(objects) + 1
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for num in range(1, size):
        if num in offsets:
            out += b"%010d 00000 n \n" % offsets[num]
        else:
            out += b"0000000000 65535 f \n"
    extra = (b" /Info %d 0 R" % info if info else b"") + trailer_extra
    out += b"trailer\n<< /Size %d /Root %d 0 R%s >>\nstartxref\n%d\n%%%%EOF\n" % (size, root, extra, xref)
    return bytes(out)


def append_update(pdf: bytes, objects: Dict[int, Body], root: int = 1) -> bytes:
    """Append an incremental update that redefines objects."""
    prev = int(pdf[pdf.rindex(b"startxref") + 9:].split()[0])
    out = bytearray(pdf)
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += _obj(num, objects[num])
    xref = len(out)
    out += b"xref\n"
    for num in sorted(offsets):
        out += b"%d 1\n%010d 00000 n \n" % (num, offsets[num])
    size = max(max(objects) + 1, 2)
    out += b"trailer\n<< /Size %d /Root %d 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (size, root, prev, xref)
    return bytes(out)


def build_compressed(direct: Dict[int, Body], packed: Dict[int, bytes], root: int = 1,
                     trailer_extra: bytes = b"") -> bytes:
    """Objects in `packed` go into an object stream; the cross-reference is a stream
    encoded with the PNG Up predictor."""
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for num in sorted(direct):
        offsets[num] = len(out)
        out += _obj(num, direct[num])
    stm_num = max(list(direct) + list(packed)) + 1
    header, body = [], bytearray()
    index = {}
    for i, num in enumerate(sorted(packed)):
        index[num] = i
        header.append(b"%d %d" % (num, len(body)))
        body += packed[num] + b"\n"
    head = b" ".join(header) + b"\n"
    data = zlib.compress(head + bytes(body))
    offsets[stm_num] = len(out)
    out += _obj(stm_num, (b"<< /Type /ObjStm /N %d /First %d /Filter /FlateDecode >>" % (len(packed), len(head)),
                          data))
    xref_num = stm_num + 1
    size = xref_num + 1
    rows: List[bytes] = []
    for num in range(size):
        if num in offsets:
            rows.append(bytes([1]) + offsets[num].to_bytes(4, "big") + bytes([0, 0]))
        elif num in packed:
            rows.append(bytes([2]) + stm_num.to_bytes(4, "big") + index[num].to_bytes(2, "big"))
        elif num == xref_num:
            rows.append(bytes([1]) + len(out).to_bytes(4, "big") + bytes([0, 0]))
        else:
            rows.append(bytes([0]) + bytes(6))
    prev = bytes(7)
    encoded = bytearray()
    for row in rows:
        encoded += bytes([2]) + bytes((row[i] - prev[i]) & 0xFF for i in range(7))
        prev = row
    xref_pos = len(out)
    out += _obj(xref_num, (b"<< /Type /XRef /Size %d /W [1 4 2] /Root %d 0 R /Filter /FlateDecode "
                           b"/DecodeParms << /Predictor 12 /Columns 7 >>%s >>" % (size, root, trailer_extra),
                           zlib.compress(bytes(encoded))))
    out += b"startxref\n%d\n%%%%EOF\n" % xref_pos
    return bytes(out)


HELVETICA = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"


def simple_page(content: bytes, extra_page: bytes = b"", extra_root: bytes = b"",
                resources: bytes = b"<< /Font << /F1 4 0 R >> >>", compress: bool = False) -> Dict[int, Body]:
    """Objects 1 catalog, 2 pages, 3 page, 4 font, 5 content."""
    return {
        1: b"<< /Type /Catalog /Pages 2 0 R" + extra_root + b" >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources " + resources +
           b" /Contents 5 0 R" + extra_page + b" >>",
        4: HELVETICA,
        5: flate(content) if compress else (b"<< >>", content),
    }
