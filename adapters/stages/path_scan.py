"""Path scan stage — scans filesystem using os.scandir and produces PathArtifact objects."""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from adapters.pipeline import ProcessingUnit, Stage

logger = logging.getLogger(__name__)


@dataclass
class PathArtifact:
    parser_name: str
    path_string: str
    artifact_type: str
    depth: int
    extension: str
    file_size: int
    modified_time: float
    parent_path: str | None
    is_dir: bool
    path_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)


class PathScanner:
    def __init__(self, file_patterns: set[str] | None = None) -> None:
        self._file_patterns = file_patterns or set()

    def scan(self, root_dir: str) -> list[PathArtifact]:
        root = Path(root_dir).resolve()
        artifacts: list[PathArtifact] = []
        root_str = str(root)
        root_stat = root.stat()
        artifacts.append(PathArtifact(
            parser_name="PathScanner",
            path_string=root_str,
            artifact_type="folder_node",
            depth=0,
            extension="",
            file_size=-1,
            modified_time=root_stat.st_mtime,
            parent_path=None,
            is_dir=True,
            path_hash=self._hash(root_str),
        ))
        stack: list[tuple[Path, int]] = [(root, 0)]
        while stack:
            current_path, current_depth = stack.pop()
            try:
                with os.scandir(current_path) as entries:
                    for entry in entries:
                        entry_path = entry.path
                        entry_depth = current_depth + 1
                        stat_info = entry.stat()
                        if entry.is_dir(follow_symlinks=False):
                            artifacts.append(PathArtifact(
                                parser_name="PathScanner",
                                path_string=entry_path,
                                artifact_type="folder_node",
                                depth=entry_depth,
                                extension="",
                                file_size=-1,
                                modified_time=stat_info.st_mtime,
                                parent_path=str(current_path),
                                is_dir=True,
                                path_hash=self._hash(entry_path),
                            ))
                            stack.append((Path(entry_path), entry_depth))
                        elif entry.is_file(follow_symlinks=False):
                            ext = Path(entry_path).suffix.lower()
                            if self._file_patterns and ext not in self._file_patterns:
                                continue
                            artifacts.append(PathArtifact(
                                parser_name="PathScanner",
                                path_string=entry_path,
                                artifact_type="content_node",
                                depth=entry_depth,
                                extension=ext,
                                file_size=stat_info.st_size,
                                modified_time=stat_info.st_mtime,
                                parent_path=str(current_path),
                                is_dir=False,
                                path_hash=self._hash(entry_path),
                                metadata={
                                    "created_time": stat_info.st_ctime,
                                    "accessed_time": stat_info.st_atime,
                                },
                            ))
            except PermissionError:
                continue
        return artifacts

    @staticmethod
    def _hash(path: str) -> str:
        normalized = path.replace("\\", "/").lower()
        return hashlib.sha256(normalized.encode()).hexdigest()


class _PathScanUnit(ProcessingUnit):
    def __init__(self, scanner: PathScanner) -> None:
        self._scanner = scanner

    def process(self, payload: dict, /) -> dict:
        root_dir = payload.get("entry_point_path") or payload.get("source")
        if not root_dir:
            raise ValueError("entry_point_path or source required in payload")
        if not os.path.exists(root_dir):
            raise FileNotFoundError(f"entry_point_path does not exist: {root_dir}")
        try:
            payload["path_artifacts"] = self._scanner.scan(root_dir)
        except (PermissionError, OSError) as e:
            logger.warning("Path scan error for %s: %s", root_dir, e)
            payload["path_artifacts"] = []
        payload["path_count"] = len(payload["path_artifacts"])
        return payload


class PathScanStage(Stage):
    def __init__(self, scanner: PathScanner) -> None:
        super().__init__("path_scan", [_PathScanUnit(scanner)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
