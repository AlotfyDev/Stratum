from __future__ import annotations

import logging
from typing import Any

from adapters.pipeline import ProcessingUnit, Stage
from adapters.cache._detector import GitDetector, GitIntegrationConfig, GitAvailability
from adapters.cache._manager import CacheManager

logger = logging.getLogger(__name__)


class _GitCommitUnit(ProcessingUnit):
    COMMIT_KEY = "git_last_known_commit"
    BRANCH_KEY = "git_last_known_branch"

    def __init__(
        self,
        cache_manager: CacheManager,
        repo_root: str,
        config: GitIntegrationConfig | None = None,
    ) -> None:
        self._cache = cache_manager
        self._repo_root = repo_root
        self._config = config or GitIntegrationConfig()

    def process(self, payload: dict, /) -> dict:
        availability = GitDetector.check(self._repo_root)
        mode = GitDetector.select_mode(availability, self._config)

        payload["git_availability"] = availability.value
        payload["git_mode"] = mode

        if mode == "off":
            payload["git_skip_pipeline"] = False
            return payload

        if mode in ("commit_gate", "diff", "full"):
            current_commit = GitDetector.get_head_commit(self._repo_root)
            if current_commit is None:
                return payload

            last_commit = self._cache.run_state.get_metadata(self.COMMIT_KEY)

            if current_commit == last_commit:
                logger.info("Git gate: HEAD unchanged (%s) — skipping pipeline", current_commit[:8])
                payload["git_skip_pipeline"] = True
                payload["cache_hits_total"] = payload.get("cache_hits_total", 0) + 1
                return payload

            payload["git_commit"] = current_commit
            payload["git_skip_pipeline"] = False
            logger.info("Git gate: commit changed %s → %s",
                       (last_commit or "none")[:8], current_commit[:8])

        return payload


class GitCommitGate(Stage):
    def __init__(
        self,
        cache_manager: CacheManager,
        repo_root: str,
        config: GitIntegrationConfig | None = None,
    ) -> None:
        super().__init__("git_commit_gate", [
            _GitCommitUnit(cache_manager, repo_root, config)
        ])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload


def is_pipeline_skippable(payload: dict) -> bool:
    return payload.get("git_skip_pipeline", False)
