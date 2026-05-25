from adapters.registries.semantic_registry import SemanticRelationRegistry


class NodeSemanticRegistry:
    """
    Per-node registry of semantic relations.
    Matches spec lines 48-58 from 05_semantic_relations.md.
    """

    def __init__(self, global_registry: SemanticRelationRegistry, node_id: str, node_type: str = "File"):
        self._registry = global_registry
        self.node_id = node_id
        self.node_type = node_type

    def get_outbound(self) -> list[dict]:
        return self._registry.get_relations_from_node(self.node_id, self.node_type)

    def get_inbound(self) -> list[dict]:
        return self._registry.get_relations_to_node(self.node_id, self.node_type)

    def add_relation(self, rel_type: str, target_id: str,
                     direction: str = "outbound",
                     confidence: float = 1.0, description: str = "",
                     tags: list[str] | None = None, metadata: dict | None = None,
                     source: str = "auto") -> bool:
        return self._registry.add_relation(
            rel_type, self.node_id, target_id,
            source_type=self.node_type, target_type=self.node_type,
            direction=direction, confidence=confidence, description=description,
            tags=tags, metadata=metadata, source=source,
        )

    def remove_relation(self, rel_type: str, target_id: str) -> bool:
        return self._registry.remove_relation(
            rel_type, self.node_id, target_id,
            self.node_type, self.node_type,
        )

    def get_relations_of_type(self, rel_type: str) -> list[dict]:
        all_out = self.get_outbound()
        return [r for r in all_out if r.get("relation_type") == rel_type]

    def get_related_nodes(self) -> list[str]:
        return self._registry.get_connected_nodes(self.node_id, self.node_type)

    def count(self) -> int:
        return len(self.get_outbound()) + len(self.get_inbound())
