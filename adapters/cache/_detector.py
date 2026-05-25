from __future__ import annotations

import enum
import os
import subprocess


class GitAvailability(enum.Enum):
    CLI_AVAILABLE = "cli"
    GITPYTHON_AVAILABLE = "gitpython"
    REPO_ONLY = "repo"
    NOT_AVAILABLE = "none"


class GitIntegrationConfig:
    def __init__(
        self,
        enabled: bool = True,
        mode: str = "auto",
        fallback_to_fs: bool = True,
        rename_similarity_threshold: int = 50,
        include_untracked: bool = False,
    ) -> None:
        self.enabled = enabled
        self.mode = mode
        self.fallback_to_fs = fallback_to_fs
        self.rename_similarity_threshold = rename_similarity_threshold
        self.include_untracked = include_untracked


class GitDetector:
    @staticmethod
    def check(repo_root: str) -> GitAvailability:
        try:
            r = subprocess.run(
                ["git", "rev-parse", "--git-dir"],
                cwd=repo_root, capture_output=True, timeout=5,
            )
            if r.returncode == 0:
                return GitAvailability.CLI_AVAILABLE
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        try:
            import git
        except ImportError:
            pass
        else:
            try:
                repo = git.Repo(repo_root, search_parent_directories=True)
                if not repo.bare:
                    return GitAvailability.GITPYTHON_AVAILABLE
            except Exception:
                pass

        git_dir = os.path.join(repo_root, ".git")
        if os.path.isdir(git_dir) or os.path.isfile(git_dir):
            return GitAvailability.REPO_ONLY

        return GitAvailability.NOT_AVAILABLE

    @staticmethod
    def select_mode(availability: GitAvailability, config: GitIntegrationConfig) -> str:
        if not config.enabled or config.mode == "off":
            return "off"

        if config.mode != "auto":
            return config.mode

        mode_map = {
            GitAvailability.CLI_AVAILABLE: "diff",
            GitAvailability.GITPYTHON_AVAILABLE: "commit_gate",
            GitAvailability.REPO_ONLY: "commit_gate",
            GitAvailability.NOT_AVAILABLE: "off",
        }
        return mode_map.get(availability, "off")

    @staticmethod
    def get_head_commit(repo_root: str, retries: int = 2) -> str | None:
        import time
        for attempt in range(retries):
            try:
                r = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=repo_root, capture_output=True, text=True, timeout=5,
                )
                if r.returncode == 0:
                    return r.stdout.strip()
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
            if attempt < retries - 1:
                time.sleep(0.1)
        return None

    @staticmethod
    def get_current_branch(repo_root: str) -> str | None:
        try:
            r = subprocess.run(
                ["git", "symbolic-ref", "--short", "HEAD"],
                cwd=repo_root, capture_output=True, text=True, timeout=5,
            )
            return r.stdout.strip() if r.returncode == 0 else None
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
