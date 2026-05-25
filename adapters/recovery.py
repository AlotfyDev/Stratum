"""Stratum — Pipeline error recovery: retry, skip, abort, and transaction support."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class RecoveryAction(Enum):
    RETRY = "retry"
    SKIP = "skip"
    SKIP_STAGE = "skip_stage"
    ABORT = "abort"
    ABORT_CLEANUP = "abort_cleanup"


@dataclass
class RetryConfig:
    max_retries: int = 3
    base_delay: float = 0.5
    backoff_factor: float = 2.0
    retryable_exceptions: tuple = (TimeoutError, ConnectionError, OSError)
    max_delay: float = 30.0


@dataclass
class StageRecoveryConfig:
    default_action: RecoveryAction = RecoveryAction.ABORT
    retry_config: RetryConfig | None = None
    skip_exceptions: tuple = ()
    abort_exceptions: tuple = (ValueError, TypeError, RuntimeError)


@dataclass
class RecoveryConfig:
    defaults: StageRecoveryConfig = field(default_factory=StageRecoveryConfig)
    per_stage: dict[str, StageRecoveryConfig] = field(default_factory=dict)

    def for_stage(self, stage_name: str) -> StageRecoveryConfig:
        return self.per_stage.get(stage_name, self.defaults)


class RecoveryContext:
    """Tracks recovery state across a pipeline run."""

    def __init__(self, config: RecoveryConfig | None = None) -> None:
        self.config = config
        self.errors: list[dict[str, Any]] = []
        self.skipped_stages: list[str] = []
        self.retry_counts: dict[str, int] = {}

    def record_error(
        self, stage_name: str, exception: Exception,
        action: RecoveryAction, attempt: int = 0,
    ) -> None:
        self.errors.append({
            "stage": stage_name,
            "exception": f"{type(exception).__name__}: {exception}",
            "action": action.value,
            "attempt": attempt,
        })
        logger.info(
            "Recovery [%s]: %s on stage '%s' (attempt %d/%d)",
            action.value, type(exception).__name__, stage_name,
            attempt, self.retry_counts.get(stage_name, 0),
        )


def compute_delay(retry_config: RetryConfig, attempt: int) -> float:
    delay = retry_config.base_delay * (retry_config.backoff_factor ** attempt)
    return min(delay, retry_config.max_delay)
