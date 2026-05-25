"""Parse stage — routes loaded items through parsers and collects artifacts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from adapters.pipeline import ProcessingUnit, Stage
from adapters.parsers.router import ParsedContentCollector

if TYPE_CHECKING:
    from adapters.parsers import Parser
    from adapters.parsers.router import ParserRouter


class _ParseAndCollectUnit(ProcessingUnit):
    def __init__(self, router: ParserRouter, extensions: dict[str, list[type[Parser]]], /) -> None:
        self._router = router
        self._extensions = extensions
        self._collector = ParsedContentCollector()

    def process(self, payload: dict, /) -> dict:
        items = payload.get("items", [])
        raw_artifacts = self._router.route(items, self._extensions)
        payload["artifacts"] = self._collector.collect(raw_artifacts)
        return payload


class _ParseAndCollectStage(Stage):
    def __init__(self, router: ParserRouter, extensions: dict[str, list[type[Parser]]], /) -> None:
        super().__init__("parse_and_collect", [_ParseAndCollectUnit(router, extensions)])

    def execute(self, payload: dict, /) -> dict:
        for unit in self.units:
            payload = unit.process(payload)
        return payload
