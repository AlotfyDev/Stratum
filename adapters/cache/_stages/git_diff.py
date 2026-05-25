from __future__ import annotations

import dataclasses
import enum
import logging
import subprocess
from typing import Any

from adapters.pipeline import ProcessingUnit, Stage
from adapters.cache._detector import GitAvailability, GitDetector, GitIntegrationConfig
from adapters.cache._manager import CacheManager

logger = logging.getLogger(__name__)

_EMPTY_TREE: str | None = None  # lazily computed via git hash-object


class GitChangeType(enum.Enum):
    ADDED = "A"
    MODIFIED = "M"
    DELETED = "D"
    RENAMED = "R"
    COPIED = "C"
    TYPE_CHANGED = "T"
    UNMERGED = "U"
    UNKNOWN = "X"


@dataclasses.dataclass(frozen=True)
class GitChange:
    change_type: GitChangeType
    path: str
    old_path: str | None = None
    similarity: int | None = None


class _GitDiffUnit(ProcessingUnit):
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
        if payload.get("git_skip_pipeline", False):
            return payload

        availability = GitDetector.check(self._repo_root)
        if availability not in (GitAvailability.CLI_AVAILABLE,):
            logger.warning("GitDiffStage requires git CLI, got %s", availability.value)
            return payload

        changes = self._run_diff()
        payload["git_changes"] = [dataclasses.asdict(c) for c in changes]

        # Store commit metadata after successful diff
        commit = GitDetector.get_head_commit(self._repo_root)
        if commit:
            from adapters.cache._stages.git_gate import _GitCommitUnit
            self._cache.run_state.set_metadata(_GitCommitUnit.COMMIT_KEY, commit)
            branch = GitDetector.get_current_branch(self._repo_root)
            if branch:
                self._cache.run_state.set_metadata(_GitCommitUnit.BRANCH_KEY, branch)

        renames = [c for c in changes if c.change_type == GitChangeType.RENAMED]
        for change in renames:
            if not change.old_path or not change.path:
                continue
            self._cache.nodes.handle_rename(change.old_path, change.path)
            logger.info("Cache rename: %s \u2192 %s", change.old_path, change.path)
            children = self._cache.nodes.cascade_rename(change.old_path, change.path)
            if children:
                logger.info("Cascade renamed %d children: %s \u2192 %s", len(children), change.old_path, change.path)

        # Flush rename changes to Kuzu so they survive process restart
        if renames:
            flushed = self._cache.flush_renames()
            logger.info("Flushed %d renamed entries to Kuzu", flushed)

        return payload

    def _run_diff(self) -> list[GitChange]:
        changes = self._try_diff("HEAD~1", "HEAD")
        if changes is not None:
            return changes
        # Single-commit repo: diff against empty tree
        changes = self._try_diff(self._get_empty_tree(), "HEAD")
        return changes or []

    def _get_empty_tree(self) -> str:
        global _EMPTY_TREE
        if _EMPTY_TREE is not None:
            return _EMPTY_TREE
        try:
            result = subprocess.run(
                ["git", "hash-object", "-t", "tree", "--stdin"],
                cwd=self._repo_root,
                capture_output=True, text=True, input="", timeout=10,
            )
            if result.returncode == 0:
                tree_hash = result.stdout.strip()
                if len(tree_hash) == 40:
                    _EMPTY_TREE = tree_hash
                    return _EMPTY_TREE
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        _EMPTY_TREE = "4b825dc642cb6eb9a060e54bf899d153036d0e5c"  # fallback
        return _EMPTY_TREE

    def _try_diff(self, base: str, target: str) -> list[GitChange] | None:
        try:
            result = subprocess.run(
                ["git", "diff", "--name-status",
                 f"--find-renames={self._config.rename_similarity_threshold}%",
                 base, target, "--"],
                cwd=self._repo_root, capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return None
            return self._parse_diff_output(result.stdout)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None

    def _parse_diff_output(self, output: str) -> list[GitChange]:
        changes: list[GitChange] = []
        for line in output.strip().splitlines():
            line = line.strip()
            if not line:
                continue

            parts = line.split("\t")
            if not parts:
                continue

            status_part = parts[0]

            if status_part.startswith("R"):
                try:
                    sim = int(status_part[1:]) if len(status_part) > 1 else 100
                except ValueError:
                    sim = 100
                if len(parts) >= 3:
                    changes.append(GitChange(
                        change_type=GitChangeType.RENAMED,
                        path=parts[2],
                        old_path=parts[1],
                        similarity=sim,
                    ))
                continue

            if status_part.startswith("C"):
                try:
                    sim = int(status_part[1:]) if len(status_part) > 1 else 100
                except ValueError:
                    sim = 100
                if len(parts) >= 3:
                    changes.append(GitChange(
                        change_type=GitChangeType.COPIED,
                        path=parts[2],
                        old_path=parts[1],
                        similarity=sim,
                    ))
                continue

            status_char = status_part[0]
            try:
                change_type = GitChangeType(status_char)
            except ValueError:
                change_type = GitChangeType.UNKNOWN

            if len(parts) >= 2:
                changes.append(GitChange(
                    change_type=change_type,
                    path=parts[1],
                ))

        return changes


class GitDiffStage(Stage):
    def __init__(
        self,
        cache_manager: CacheManager,
        repo_root: str,
        config: GitIntegrationConfig | None = None,
    ) -> None:
        super().__init__("git_diff", [
            _GitDiffUnit(cache_manager, repo_root, config)
        ])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
