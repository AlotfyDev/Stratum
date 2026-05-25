"""Loader stage — loads content from disk into pipeline payload."""

from __future__ import annotations

import hashlib
from pathlib import Path

from adapters.pipeline import Loader, ProcessingUnit, Stage


class DiskFileLoader(Loader):
    def __init__(self, file_pattern: str = "*", recursive: bool = True) -> None:
        self._file_pattern = file_pattern
        self._recursive = recursive

    def load(self, source_dir: str, /) -> list[dict]:
        items = []
        source = Path(source_dir)
        if self._recursive:
            files = list(source.rglob(self._file_pattern))
        else:
            files = list(source.glob(self._file_pattern))
        for filepath in files:
            if not filepath.is_file():
                continue
            ext = filepath.suffix.lower()
            if ext not in {".md", ".txt", ".py", ".json"}:
                continue
            try:
                text = filepath.read_text(encoding="utf-8", errors="ignore")[:1000]
            except Exception:
                continue
            label = ext if ext else "Document"
            id_ = hashlib.sha256(str(filepath.resolve()).encode()).hexdigest()
            items.append({
                "id": id_,
                "text": text,
                "label": label,
                "path": str(filepath),
                "ext": ext,
                "content": text,
                "raw": text,
                "properties": {},
            })
        return items


class DirectoryLoader(Loader):
    def load(self, source_dir: str, /) -> list[dict]:
        items = []
        source = Path(source_dir)
        for filepath in source.rglob("*"):
            if not filepath.is_file():
                continue
            ext = filepath.suffix.lower()
            if ext not in {".md", ".txt", ".py", ".json"}:
                continue
            try:
                text = filepath.read_text(encoding="utf-8", errors="ignore")[:1000]
            except Exception:
                continue
            label = ext if ext else "Document"
            id_ = hashlib.sha256(str(filepath.resolve()).encode()).hexdigest()
            rel_path = str(filepath.relative_to(source))
            items.append({
                "id": id_,
                "text": text,
                "label": label,
                "properties": {"path": rel_path},
            })
        return items


class _LoaderUnit(ProcessingUnit):
    def __init__(self, loader: Loader) -> None:
        self._loader = loader

    def process(self, payload: dict, /) -> dict:
        payload["items"] = self._loader.load(payload["source"])
        return payload


class _LoaderStage(Stage):
    def __init__(self, loader: Loader) -> None:
        super().__init__("load", [_LoaderUnit(loader)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
