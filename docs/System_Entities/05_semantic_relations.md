# Semantic Relations

Each node composes a `SemanticRelations` sub-component that tracks non-hierarchical relationships.

## Enums

```python
class SemanticRelationType(str, Enum):
    DEPENDS_ON = "depends_on"         # File A depends on File B
    REFERENCES = "references"         # File A references File B
    IMPORTS = "imports"               # Module imports
    CONTAINS_SEMANTIC = "contains_semantic"  # Folder contains files with semantic grouping
    SIMILAR_TO = "similar_to"         # Content/type similarity
    PRECEDES = "precedes"             # Execution/processing order
    GROUPED_WITH = "grouped_with"     # User-defined grouping
    CUSTOM = "custom"                 # Extensible custom relation

class RelationDirection(str, Enum):
    OUTBOUND = "outbound"  # This node → target
    INBOUND = "inbound"    # Target → this node
    BIDIRECTIONAL = "bidirectional"
```

## SemanticRelation

```python
class SemanticRelation(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    relation_type: SemanticRelationType
    source_id: UUID
    target_id: UUID
    direction: RelationDirection = RelationDirection.OUTBOUND
    confidence: float = 1.0              # 0.0-1.0 for inferred relations
    description: str = ""
    tags: list[str] = []                 # User-defined tags for filtering
    metadata: dict[str, Any] = {}        # Extensible payload
    
    def reverse(self) -> "SemanticRelation":
        """Return a relation with swapped source/target."""
        ...
```

## NodeSemanticRegistry

Per-node registry of semantic relations.

```python
class NodeSemanticRegistry(BaseModel):
    """Per-node registry of semantic relations."""
    node_id: UUID
    outbound: dict[UUID, SemanticRelation] = {}   # relations FROM this node
    inbound: dict[UUID, SemanticRelation] = {}    # relations TO this node
    
    def add_relation(self, relation: SemanticRelation) -> None: ...
    def remove_relation(self, relation_id: UUID) -> None: ...
    def get_relations_of_type(self, rel_type: SemanticRelationType) -> list[SemanticRelation]: ...
    def get_related_nodes(self) -> list[UUID]: ...
    def count(self) -> int: ...
```

## SemanticRelationRegistry (Global)

Global registry for all semantic relations across all nodes.

```python
class SemanticRelationRegistry(BaseModel):
    """
    Global registry for all semantic relations across all nodes.
    Enables cross-node queries, graph traversal, and context-aware filtering.
    """
    relations: dict[UUID, SemanticRelation] = {}
    type_index: dict[SemanticRelationType, list[UUID]] = {}   # Relations by type
    source_index: dict[UUID, list[UUID]] = {}                 # Relations by source node
    target_index: dict[UUID, list[UUID]] = {}                 # Relations by target node
    
    def add_relation(self, relation: SemanticRelation) -> None: ...
    def remove_relation(self, relation_id: UUID) -> None: ...
    def get_relation(self, relation_id: UUID) -> SemanticRelation: ...
    
    def get_relations_by_type(self, rel_type: SemanticRelationType) -> list[SemanticRelation]: ...
    def get_relations_from_node(self, source_id: UUID) -> list[SemanticRelation]: ...
    def get_relations_to_node(self, target_id: UUID) -> list[SemanticRelation]: ...
    
    def get_connected_nodes(self, node_id: UUID) -> list[UUID]:
        """All nodes connected to this node (inbound + outbound)."""
        ...
    
    def find_path(self, source_id: UUID, target_id: UUID, max_depth: int = 10) -> list[UUID]:
        """BFS/DFS to find semantic path between two nodes."""
        ...
    
    def get_subgraph(self, context: Context) -> list[SemanticRelation]:
        """Extract relations that belong to a specific context."""
        ...
```
