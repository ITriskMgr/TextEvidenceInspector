"""Convert code point offsets in a Python string to Tk text indices.

Tk 8.6 counts columns ("line.col") in UTF-16 units, so a non-BMP character
such as an emoji occupies two columns, while "+N chars" arithmetic counts
characters. Tk 9 counts code points in both. Using "line.0 + col chars" with
the code point column is therefore correct for both versions. Only "\\n" ends
a Tk line; "\\r" is an ordinary character.
"""
from __future__ import annotations

from bisect import bisect_right
from typing import List


class OffsetMapper:
    def __init__(self, text: str):
        self.newlines: List[int] = [i for i, ch in enumerate(text) if ch == "\n"]

    def index(self, offset: int) -> str:
        line = bisect_right(self.newlines, offset - 1)   # newlines strictly before offset
        line_start = self.newlines[line - 1] + 1 if line else 0
        return f"{line + 1}.0 + {offset - line_start} chars"


def tk_index(text: str, offset: int) -> str:
    return OffsetMapper(text).index(offset)
