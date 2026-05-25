"""File system watcher stage — continuous watching via watchdog."""

from __future__ import annotations

import hashlib
import logging
import os
import threading
from typing import Any, Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from adapters.cache._manager import CacheManager
from adapters.cache._stages.cache_filter import CacheFilterStage
from adapters.graph import KuzuGraphAdapter
from adapters.interfaces import VectorIndexAdapter
from adapters.pipeline import Stage
from adapters.stages.path_scan import PathScanner
from adapters.stages.path_to_taxonomy import PathToTaxonomyConverter, PathToTaxonomyStage

logger = logging.getLogger(__name__)

_active_daemon: FileSystemWatcherDaemon | None = None


def get_active_daemon() -> FileSystemWatcherDaemon | None:
    global _active_daemon
    return _active_daemon


def _compute_hash(path: str) -> str:
    normalized = path.replace("\\", "/").lower()
    return hashlib.sha256(normalized.encode()).hexdigest()


class _WatchEventHandler(FileSystemEventHandler):
    """Accumulates filesystem events and triggers debounced re-scans."""

    def __init__(
        self,
        entry_point: str,
        scanner: PathScanner,
        cache_filter_stage: CacheFilterStage | None,
        taxonomy_stage: PathToTaxonomyStage,
        cache_manager: CacheManager | None,
        debounce_seconds: float,
        write_lock: threading.Lock,
        callback: Callable[[str, str, dict], None] | None = None,
    ) -> None:
        super().__init__()
        self._entry_point = entry_point
        self._scanner = scanner
        self._cache_filter_stage = cache_filter_stage
        self._taxonomy_stage = taxonomy_stage
        self._cache_manager = cache_manager
        self._debounce_seconds = debounce_seconds
        self._write_lock = write_lock
        self._callback = callback

        self._pending: set[str] = set()
        self._pending_lock = threading.Lock()
        self._data_ready = threading.Event()
        self._last_result: dict | None = None
        self._timer: threading.Timer | None = None
        self._running = False

    def start(self) -> None:
        self._running = True
        self._schedule_timer()

    def stop(self) -> None:
        self._running = False
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule_timer(self) -> None:
        if not self._running:
            return
        self._timer = threading.Timer(self._debounce_seconds, self._on_debounce)
        self._timer.daemon = True
        self._timer.start()

    def run_immediate(self) -> dict:
        artifacts = self._scanner.scan(self._entry_point)
        payload = self._build_payload(artifacts)
        with self._write_lock:
            payload = self._apply_filters(payload)
            payload = self._taxonomy_stage.execute(payload)
        if self._cache_manager is not None:
            try:
                self._cache_manager.refresh(["nodes"])
            except Exception:
                pass
        return self._build_result(len(artifacts), set(), payload)

    def _on_debounce(self) -> None:
        if not self._running:
            return

        if not os.path.isdir(self._entry_point):
            logger.warning("Entry point deleted, stopping watcher: %s", self._entry_point)
            self.stop()
            return

        with self._pending_lock:
            if not self._pending:
                self._schedule_timer()
                return
            pending = set(self._pending)
            self._pending.clear()

        try:
            artifacts = self._scanner.scan(self._entry_point)
            payload = self._build_payload(artifacts)

            with self._write_lock:
                payload = self._apply_filters(payload)
                payload = self._taxonomy_stage.execute(payload)

            if self._cache_manager is not None:
                try:
                    self._cache_manager.refresh(["nodes"])
                except Exception:
                    pass

            result = self._build_result(len(pending), pending, payload)

            with self._pending_lock:
                self._last_result = result
                self._data_ready.set()

            if self._callback:
                try:
                    self._callback("filesystem_change", self._entry_point, result)
                except Exception as e:
                    logger.warning("Watch callback error: %s", e)

        except Exception as e:
            logger.warning("Debounce scan error for %s: %s", self._entry_point, e)

        self._schedule_timer()

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._add(event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._add(event.src_path)

    def on_deleted(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._add(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._add(event.src_path)
            if event.dest_path:
                self._add(event.dest_path)

    def _add(self, path: str) -> None:
        with self._pending_lock:
            self._pending.add(path)

    def _build_payload(self, artifacts: list) -> dict:
        return {
            "entry_point_path": self._entry_point,
            "source": self._entry_point,
            "path_artifacts": artifacts,
            "path_count": len(artifacts),
        }

    def _apply_filters(self, payload: dict) -> dict:
        if self._cache_filter_stage is not None:
            return self._cache_filter_stage.execute(payload)
        scanned_paths = {a.path_string for a in payload.get("path_artifacts", [])}
        new_items = [
            {"path": p, "path_hash": _compute_hash(p), "lifecycle_state": "created"}
            for p in scanned_paths
        ]
        payload["cache_classification"] = {
            "new": new_items, "active": [], "changed": [],
            "deleted": [], "unknown": [], "by_hash": {},
        }
        payload["uncached_items"] = new_items
        payload["cache_hits"] = 0
        return payload

    def _build_result(self, event_count: int, pending: set[str], payload: dict) -> dict:
        cc = payload.get("cache_classification", {})

        def _pluck(items: list) -> list[str]:
            result: list[str] = []
            for item in items:
                if isinstance(item, dict):
                    p = item.get("path") or item.get("path_string")
                    if p:
                        result.append(p)
            return sorted(result)

        return {
            "event_count": event_count,
            "entry_point": self._entry_point,
            "pending_paths": sorted(pending),
            "new_paths": _pluck(cc.get("new", [])),
            "modified_paths": _pluck(cc.get("changed", [])),
            "deleted_paths": _pluck(cc.get("deleted", [])),
            "cache_classification": {
                "new": _pluck(cc.get("new", [])),
                "active": _pluck(cc.get("active", [])),
                "deleted": _pluck(cc.get("deleted", [])),
            },
            "pipeline_result": {
                "path_count": payload.get("path_count", 0),
                "path_nodes_count": payload.get("path_nodes_count", 0),
                "path_taxonomy_metrics": payload.get("path_taxonomy_metrics", {}),
                "path_content_ids_removed": payload.get("path_content_ids_removed", 0),
            },
        }

    def wait_for_result(self, timeout: float | None = None) -> dict | None:
        self._data_ready.wait(timeout)
        self._data_ready.clear()
        with self._pending_lock:
            return self._last_result

    def peek_result(self) -> dict | None:
        with self._pending_lock:
            return self._last_result


class FileSystemWatcherStage(Stage):
    """Stage that watches a directory and processes changes through the pipeline."""

    def __init__(
        self,
        entry_point: str,
        graph: KuzuGraphAdapter,
        cache_manager: CacheManager | None = None,
        file_patterns: set[str] | None = None,
        debounce_seconds: float = 1.0,
        vector_index: VectorIndexAdapter | None = None,
    ) -> None:
        super().__init__("file_system_watcher", [])
        self._entry_point = entry_point
        self._graph = graph
        self._cache_manager = cache_manager
        self._file_patterns = file_patterns
        self._debounce_seconds = debounce_seconds
        self._vector_index = vector_index
        self._write_lock = threading.Lock()
        self._observer: Observer | None = None
        self._handler: _WatchEventHandler | None = None
        self._owned = False

    def _setup(self, entry_point: str) -> None:
        scanner = PathScanner(self._file_patterns)
        converter = PathToTaxonomyConverter(self._graph)
        cache_filter_stage = (
            CacheFilterStage(self._cache_manager)
            if self._cache_manager is not None
            else None
        )
        taxonomy_stage = PathToTaxonomyStage(
            converter, vector_index=self._vector_index, cache_manager=self._cache_manager
        )

        self._handler = _WatchEventHandler(
            entry_point=entry_point,
            scanner=scanner,
            cache_filter_stage=cache_filter_stage,
            taxonomy_stage=taxonomy_stage,
            cache_manager=self._cache_manager,
            debounce_seconds=self._debounce_seconds,
            write_lock=self._write_lock,
        )

    def execute(self, payload: dict, /) -> dict:
        entry_point = (
            payload.get("entry_point_path") or payload.get("source") or self._entry_point
        )
        if not os.path.isdir(entry_point):
            raise NotADirectoryError(f"entry_point is not a directory: {entry_point}")

        mode = payload.get("mode", "watch")

        if mode == "one-shot":
            self._setup(entry_point)
            result = self._handler.run_immediate()
            return result

        if self._handler is None:
            self._setup(entry_point)

        result = self._handler.peek_result()
        if result is not None:
            return result

        if self._observer is None:
            from watchdog.observers import Observer as _Observer

            self._observer = _Observer()
            self._observer.schedule(self._handler, entry_point, recursive=True)
            self._observer.start()
            self._handler.start()

        return self._handler.wait_for_result(timeout=None) or {
            "event_count": 0,
            "entry_point": entry_point,
        }

    def stop(self) -> None:
        if self._handler is not None:
            self._handler.stop()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except Exception:
                pass
            self._observer = None


class FileSystemWatcherDaemon:
    """Thread-based daemon that runs FileSystemWatcherStage continuously."""

    def __init__(
        self,
        entry_point: str,
        graph: KuzuGraphAdapter,
        cache_manager: CacheManager | None = None,
        file_patterns: set[str] | None = None,
        debounce: float = 1.0,
        callback: Callable[[str, str, dict], None] | None = None,
        vector_index: VectorIndexAdapter | None = None,
    ) -> None:
        self._entry_point = entry_point
        self._graph = graph
        self._cache_manager = cache_manager
        self._file_patterns = file_patterns
        self._debounce = debounce
        self._callback = callback
        self._vector_index = vector_index
        self._observer: Observer | None = None
        self._handler: _WatchEventHandler | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._started = threading.Event()

    def start(self) -> None:
        global _active_daemon
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._started.wait(timeout=10)
        _active_daemon = self

    def _run(self) -> None:
        scanner = PathScanner(self._file_patterns)
        converter = PathToTaxonomyConverter(self._graph)
        cache_filter_stage = (
            CacheFilterStage(self._cache_manager)
            if self._cache_manager is not None
            else None
        )
        taxonomy_stage = PathToTaxonomyStage(
            converter, vector_index=self._vector_index, cache_manager=self._cache_manager
        )
        write_lock = threading.Lock()

        self._handler = _WatchEventHandler(
            entry_point=self._entry_point,
            scanner=scanner,
            cache_filter_stage=cache_filter_stage,
            taxonomy_stage=taxonomy_stage,
            cache_manager=self._cache_manager,
            debounce_seconds=self._debounce,
            write_lock=write_lock,
            callback=self._callback,
        )

        self._observer = Observer()
        self._observer.schedule(self._handler, self._entry_point, recursive=True)
        self._observer.start()
        self._handler.start()
        self._started.set()

        try:
            while self._running:
                self._handler._data_ready.wait(timeout=1.0)
                self._handler._data_ready.clear()
        except Exception:
            pass
        finally:
            self._cleanup()

    def _cleanup(self) -> None:
        if self._handler is not None:
            self._handler.stop()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except Exception:
                pass
            self._observer = None

    def stop(self) -> None:
        global _active_daemon
        self._running = False
        if self._handler is not None:
            self._handler.stop()
        self._cleanup()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        _active_daemon = None

    def wait_for_events(self, timeout: float = 5.0) -> dict | None:
        if self._handler is not None:
            return self._handler.wait_for_result(timeout=timeout)
        return None

    def is_alive(self) -> bool:
        if self._thread is not None:
            return self._thread.is_alive()
        return False

    @property
    def entry_point(self) -> str:
        return self._entry_point
