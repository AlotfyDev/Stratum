"""Git-Stratum bidirectional sync stages."""

from __future__ import annotations

import logging
import os
import subprocess

import pathspec

from adapters.pipeline import ProcessingUnit, Stage

logger = logging.getLogger(__name__)


class _GitignoreDetectUnit(ProcessingUnit):
    """Parse .gitignore and mark is_gitignored on File/Folder nodes."""

    def __init__(self, graph) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        repo_root = payload.get("git_root", "") or self._detect_repo_root()
        if not repo_root:
            logger.warning("No git repo detected, skipping gitignore detection")
            return payload

        patterns = self._load_gitignore_patterns(repo_root)
        if not patterns:
            payload["gitignore_count"] = 0
            payload["gitignore_patterns"] = 0
            return payload

        spec = pathspec.PathSpec.from_lines("gitwildmatch", patterns)

        files = self._graph.execute(
            "MATCH (f:File) RETURN f.id AS id, f.name AS name, f.path_hash AS ph"
        ) or []
        folders = self._graph.execute(
            "MATCH (f:Folder) RETURN f.id AS id, f.name AS name, f.path_hash AS ph"
        ) or []

        matched_count = 0
        for f in files:
            path = f.get("name", "")
            is_ignored = spec.match_file(path)
            try:
                self._graph.execute(
                    "MATCH (f:File {id: $id}) SET f.is_gitignored = $val",
                    {"id": f["id"], "val": is_ignored},
                )
                if is_ignored:
                    matched_count += 1
            except Exception as e:
                logger.debug("Failed to set is_gitignored on File %s: %s", f.get("id"), e)

        for f in folders:
            path = f.get("name", "")
            is_ignored = spec.match_file(path)
            try:
                self._graph.execute(
                    "MATCH (f:Folder {id: $id}) SET f.is_gitignored = $val",
                    {"id": f["id"], "val": is_ignored},
                )
            except Exception:
                pass

        payload["gitignore_count"] = matched_count
        payload["gitignore_patterns"] = len(patterns)
        logger.info(
            "Applied gitignore: %d files ignored, %d patterns",
            matched_count,
            len(patterns),
        )
        return payload

    @staticmethod
    def _detect_repo_root() -> str:
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() if result.returncode == 0 else ""
        except Exception:
            return ""

    @staticmethod
    def _load_gitignore_patterns(repo_root: str) -> list[str]:
        patterns: list[str] = []
        gitignore_path = os.path.join(repo_root, ".gitignore")
        if os.path.isfile(gitignore_path):
            with open(gitignore_path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        patterns.append(line)
        return patterns


class GitignoreStage(Stage):
    def __init__(self, graph) -> None:
        super().__init__("gitignore", [_GitignoreDetectUnit(graph)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload


class _GitUntrackedStageUnit(ProcessingUnit):
    """Find Stratum-tracked files NOT tracked by git, run git add."""

    def __init__(self, graph) -> None:
        self._graph = graph

    def process(self, payload: dict, /) -> dict:
        repo_root = payload.get("git_root", "") or self._detect_repo_root()
        if not repo_root:
            logger.warning("No git repo, skipping untracked stage")
            return payload

        files = self._graph.execute(
            "MATCH (f:File)-[:FILE_HAS_PATH]->(p:Path) "
            "WHERE f.lifecycle_state = 'created' "
            "AND (f.is_gitignored IS NULL OR f.is_gitignored = false) "
            "RETURN f.id AS id, f.name AS name, p.path_str AS path_str"
        ) or []

        if not files:
            payload["staged_count"] = 0
            payload["staged_files"] = []
            return payload

        staged: list[str] = []
        for f in files:
            abs_path = f.get("path_str", "")
            if not abs_path or not os.path.isfile(abs_path):
                continue
            status = subprocess.run(
                ["git", "status", "--porcelain", abs_path],
                capture_output=True,
                text=True,
                timeout=10,
                cwd=repo_root,
            )
            if status.returncode == 0 and status.stdout.startswith("??"):
                result = subprocess.run(
                    ["git", "add", abs_path],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    cwd=repo_root,
                )
                if result.returncode == 0:
                    staged.append(f.get("name", ""))
                    logger.info("Staged: %s", f.get("name"))

        payload["staged_count"] = len(staged)
        payload["staged_files"] = staged
        logger.info("Staged %d files: %s", len(staged), staged)
        return payload

    @staticmethod
    def _detect_repo_root() -> str:
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() if result.returncode == 0 else ""
        except Exception:
            return ""


class GitStageUntrackedStage(Stage):
    def __init__(self, graph) -> None:
        super().__init__("stage_untracked", [_GitUntrackedStageUnit(graph)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload


class _GitCommitStageUnit(ProcessingUnit):
    """Commit staged changes or return notification."""

    def __init__(self, auto_commit: bool = False) -> None:
        self._auto_commit = auto_commit

    def process(self, payload: dict, /) -> dict:
        repo_root = payload.get("git_root", "") or self._detect_repo_root()
        if not repo_root:
            return payload

        result = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=repo_root,
        )
        staged_files = [f for f in result.stdout.splitlines() if f.strip()]

        if not staged_files:
            payload["commit_ready"] = False
            return payload

        payload["commit_ready"] = True
        payload["commit_staged_files"] = staged_files
        payload["commit_suggestion"] = (
            f"Stratum sync: {len(staged_files)} file(s) added"
        )

        if self._auto_commit:
            try:
                commit_msg = payload.get("commit_message") or payload["commit_suggestion"]
                subprocess.run(
                    ["git", "commit", "-m", commit_msg],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    cwd=repo_root,
                )
                payload["commit_hash"] = self._get_head_hash(repo_root)
                payload["committed"] = True
                logger.info("Auto-committed: %s", commit_msg)
            except Exception as e:
                logger.error("Auto-commit failed: %s", e)
                payload["committed"] = False

        return payload

    @staticmethod
    def _get_head_hash(repo_root: str) -> str:
        try:
            r = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
                cwd=repo_root,
            )
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""

    @staticmethod
    def _detect_repo_root() -> str:
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() if result.returncode == 0 else ""
        except Exception:
            return ""


class GitCommitStage(Stage):
    def __init__(self, auto_commit: bool = False) -> None:
        super().__init__("git_commit", [_GitCommitStageUnit(auto_commit)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
