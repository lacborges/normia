"""Undo for everything that is stored in the document, by keeping earlier states of it."""

from __future__ import annotations

import zlib

from normia.core.models import Standard


class UndoHistory:
    """The states are compressed. Pictures are shared, because they never change."""

    def __init__(self, standard: Standard, limit: int = 100):
        self._limit = limit
        self._undo: list[bytes] = []
        self._redo: list[bytes] = []
        self._present = self._pack(standard)
        self._saved = self._present

    @staticmethod
    def _pack(standard: Standard) -> bytes:
        return zlib.compress(standard.model_dump_json(exclude={"pictures"}).encode(), 1)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def is_saved(self) -> bool:
        return self._present == self._saved

    def mark_saved(self) -> None:
        self._saved = self._present

    def remember(self, standard: Standard) -> bool:
        """Call after a change. Returns False if nothing is different."""
        state = self._pack(standard)
        if state == self._present:
            return False
        self._undo.append(self._present)
        del self._undo[: -self._limit]
        self._redo.clear()
        self._present = state
        return True

    def undo(self, standard: Standard) -> Standard:
        return self._step(self._undo, self._redo, standard)

    def redo(self, standard: Standard) -> Standard:
        return self._step(self._redo, self._undo, standard)

    def _step(self, source: list[bytes], target: list[bytes], standard: Standard) -> Standard:
        target.append(self._present)
        self._present = source.pop()
        result = Standard.model_validate_json(zlib.decompress(self._present))
        result.pictures = standard.pictures
        return result
