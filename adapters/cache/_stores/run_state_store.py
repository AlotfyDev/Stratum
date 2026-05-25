from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict
from typing import Any

from adapters.cache._models import RunStateEntry


class RunStateStore:
    def __init__(self) -> None:
        self._runs: dict[str, list[RunStateEntry]] = {}
        self._metadata: dict[str, str] = {}
        self._checkpoint_path: str | None = None

    def get_last_run(self, pipeline_name: str) -> RunStateEntry | None:
        runs = self._runs.get(pipeline_name)
        if runs:
            return runs[0]
        return None

    def get_history(self, pipeline_name: str, limit: int = 10) -> list[RunStateEntry]:
        runs = self._runs.get(pipeline_name, [])
        return runs[:limit]

    def record_run(self, entry: RunStateEntry) -> None:
        entry.run_id = entry.run_id or str(uuid.uuid4())
        if entry.pipeline_name not in self._runs:
            self._runs[entry.pipeline_name] = []
        self._runs[entry.pipeline_name].insert(0, entry)
        if len(self._runs[entry.pipeline_name]) > 100:
            self._runs[entry.pipeline_name] = self._runs[entry.pipeline_name][:100]

    def get_metadata(self, key: str) -> str | None:
        return self._metadata.get(key)

    def set_metadata(self, key: str, value: str) -> None:
        self._metadata[key] = value

    def clear(self) -> None:
        self._runs.clear()
        self._metadata.clear()

    def size(self) -> int:
        return sum(len(v) for v in self._runs.values())

    def stats(self) -> dict[str, Any]:
        return {
            "size": self.size(),
            "pipeline_count": len(self._runs),
            "metadata_count": len(self._metadata),
        }

    def save_checkpoint(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
        runs_serialized: dict[str, list[dict]] = {}
        for pipeline_name, entries in self._runs.items():
            runs_serialized[pipeline_name] = [asdict(e) for e in entries]
        with open(os.path.join(path, "runs.json"), "w") as f:
            json.dump({"runs": runs_serialized, "metadata": self._metadata}, f)

    def load_checkpoint(self, path: str) -> None:
        filepath = os.path.join(path, "runs.json")
        if not os.path.exists(filepath):
            return
        with open(filepath) as f:
            data = json.load(f)
        self._metadata = data.get("metadata", {})
        runs_data = data.get("runs", {})
        for pipeline_name, entries in runs_data.items():
            self._runs[pipeline_name] = [RunStateEntry(**e) for e in entries]
