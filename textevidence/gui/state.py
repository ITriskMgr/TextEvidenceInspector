"""Toolkit-independent desktop state: passage origin, freshness and analysis generations.

Every edit of the passage or of an analysis setting increments the generation.
A result is current only when it was produced for the current generation, so
results computed for an older snapshot can never replace or masquerade as
current findings.
"""
from __future__ import annotations

from typing import Optional

from ..inputs import (KIND_EDITED_EXAMPLE, KIND_EDITED_FILE, KIND_EXAMPLE, KIND_PASTE, SourceText,
                      from_text)
from ..model import AnalysisResult


class Session:
    def __init__(self):
        self.origin: Optional[SourceText] = None     # file, example, document or import as loaded
        self.loaded_text: str = ""
        self.generation = 0
        self.result: Optional[AnalysisResult] = None
        self.result_generation = -1
        self.running_generation: Optional[int] = None
        self.dirty = False                           # passage differs from what was loaded

    # ------------------------------------------------------------ changes
    def load(self, source: Optional[SourceText]) -> None:
        self.origin = source
        self.loaded_text = source.text if source else ""
        self.dirty = False
        self.result = None
        self.result_generation = -1
        self.generation += 1

    def editor_changed(self, text: str) -> None:
        self.generation += 1
        self.dirty = text != self.loaded_text

    def settings_changed(self) -> None:
        self.generation += 1

    def clear(self) -> None:
        self.load(None)

    # ------------------------------------------------------------ analysis
    def snapshot(self, editor_text: str) -> SourceText:
        """Immutable source for the current editor text (raises InputError when invalid)."""
        origin = self.origin
        if origin is not None and editor_text == origin.text:
            return origin
        if origin is None:
            return from_text(editor_text, KIND_PASTE)
        kind = KIND_EDITED_EXAMPLE if origin.kind in (KIND_EXAMPLE, KIND_EDITED_EXAMPLE) else KIND_EDITED_FILE
        return from_text(editor_text, kind, origin=origin)

    def begin(self) -> int:
        self.running_generation = self.generation
        return self.generation

    def accept(self, generation: int, result: AnalysisResult) -> bool:
        """Store a finished result only if it belongs to the current generation."""
        if self.running_generation == generation:
            self.running_generation = None
        if generation != self.generation:
            return False
        self.result = result
        self.result_generation = generation
        return True

    def cancel(self) -> None:
        self.running_generation = None

    @property
    def running(self) -> bool:
        return self.running_generation is not None

    @property
    def is_current(self) -> bool:
        return self.result is not None and self.result_generation == self.generation

    @property
    def is_stale(self) -> bool:
        return self.result is not None and not self.is_current
