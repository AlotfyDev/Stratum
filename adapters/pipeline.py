"""Stratum — Pipeline orchestration layer with error recovery support."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any

from adapters.recovery import (
    RecoveryAction,
    RecoveryConfig,
    RecoveryContext,
    StageRecoveryConfig,
    compute_delay,
)

logger = logging.getLogger(__name__)


class ProcessingUnit(ABC):
    @abstractmethod
    def process(self, payload: dict, /) -> dict:
        ...


class Stage(ABC):
    def __init__(self, name: str, units: list[ProcessingUnit] | None = None) -> None:
        self.name = name
        self.units = units or []

    @abstractmethod
    def execute(self, payload: dict, /) -> dict:
        ...


class Pipeline(ABC):
    def __init__(
        self,
        stages: list[Stage] | None = None,
        recovery_config: RecoveryConfig | None = None,
    ) -> None:
        self.stages = stages or []
        self.recovery_config = recovery_config

    def _execute_stage(self, stage: Stage, payload: dict) -> dict:
        if self.recovery_config is None:
            return stage.execute(payload)

        cfg = self.recovery_config.for_stage(stage.name)
        retry_cfg = cfg.retry_config
        ctx = RecoveryContext(self.recovery_config)
        last_exception: Exception | None = None

        max_retries = retry_cfg.max_retries if retry_cfg else 0
        retryable = retry_cfg.retryable_exceptions if retry_cfg else ()

        def _flush_errors(p: dict) -> None:
            if ctx.errors:
                p.setdefault("pipeline_errors", []).extend(ctx.errors)
                ctx.errors.clear()

        for attempt in range(max_retries + 1):
            try:
                result = stage.execute(payload)
                _flush_errors(result)
                return result
            except retryable as e:
                last_exception = e
                ctx.retry_counts[stage.name] = attempt + 1
                if attempt < max_retries:
                    delay = compute_delay(retry_cfg, attempt) if retry_cfg else 0.5
                    logger.info(
                        "Retry %d/%d for stage '%s' after %.1fs: %s",
                        attempt + 1, max_retries, stage.name, delay, e,
                    )
                    time.sleep(delay)
                else:
                    ctx.record_error(stage.name, e, RecoveryAction.ABORT, attempt)
                    _flush_errors(payload)
                    raise
            except cfg.abort_exceptions as e:
                ctx.record_error(stage.name, e, RecoveryAction.ABORT, 0)
                _flush_errors(payload)
                raise
            except cfg.skip_exceptions as e:
                ctx.record_error(stage.name, e, RecoveryAction.SKIP_STAGE, 0)
                _flush_errors(payload)
                logger.warning("Skipping stage '%s': %s", stage.name, e)
                return payload
            except Exception as e:
                action = cfg.default_action
                ctx.record_error(stage.name, e, action, 0)
                _flush_errors(payload)
                if action in (RecoveryAction.ABORT, RecoveryAction.ABORT_CLEANUP):
                    raise
                if action in (RecoveryAction.SKIP_STAGE, RecoveryAction.SKIP):
                    logger.warning("Skipping stage '%s': %s", stage.name, e)
                    return payload
                raise

        if last_exception is not None:
            _flush_errors(payload)
            raise last_exception
        return payload

    def _run_stages(self, payload: dict) -> dict:
        for stage in self.stages:
            payload = self._execute_stage(stage, payload)
        return payload

    @abstractmethod
    def run(self, input_data: Any, /) -> Any:
        ...


class Loader(ABC):
    @abstractmethod
    def load(self, source: Any, /) -> list[dict]:
        ...
