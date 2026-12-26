"""Original files on disk, one folder per document."""

import shutil
from contextlib import suppress
from pathlib import Path


class FileStore:
    def __init__(self, root: Path):
        self._root = root

    def path(self, document_id: str, number: int, extension: str) -> Path:
        return self._root / document_id / f"{number}.{extension}"

    def save(self, document_id: str, number: int, extension: str, data: bytes) -> None:
        path = self.path(document_id, number, extension)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def delete(self, document_id: str) -> None:
        """Fails if anything is left: the caller must not say that it is gone."""
        with suppress(FileNotFoundError):
            shutil.rmtree(self._root / document_id)
