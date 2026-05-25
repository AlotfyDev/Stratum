# Context System

## Context

A `Context` groups nodes and their semantic relations under a named scope. The system owns all context instances via `ContextRegistry`.

```python
class ContextScope(str, Enum):
    USER_DEFINED = "user_defined"       # Manually created by user
    AUTO_DISCOVERED = "auto_discovered" # Inferred by system (e.g., dependency clusters)
    PROJECT = "project"                 # Project-scoped context
    FEATURE = "feature"                 # Feature-scoped context
    TEMPORARY = "temporary"             # Session-based, non-persisted

class Context(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    name: str
    description: str = ""
    scope: ContextScope = ContextScope.USER_DEFINED
    participants: list[UUID] = []              # Node IDs participating in this context
    semantic_relations: list[UUID] = []        # Relation IDs relevant to this context
    tags: list[str] = []                       # User-defined tags for filtering
    metadata: dict[str, Any] = {}              # Extensible payload
    
    def add_participant(self, node_id: UUID) -> None: ...
    def remove_participant(self, node_id: UUID) -> None: ...
    def add_relation(self, relation_id: UUID) -> None: ...
    def remove_relation(self, relation_id: UUID) -> None: ...
    def get_participant_nodes(self, registry: FileSystemRegistry) -> list[FileSystemNode]: ...
    def get_relations(self, semantic_registry: "SemanticRelationRegistry") -> list[SemanticRelation]: ...
```

## ContextRegistry

System-owned registry for all Context instances.

```python
class ContextRegistry(BaseModel):
    """
    System-owned registry for all Context instances.
    The FileSystemRegistry holds a reference to this registry.
    """
    contexts: dict[UUID, Context] = {}
    name_index: dict[str, UUID] = {}  # Quick lookup by name
    
    def create_context(self, name: str, description: str = "", scope: ContextScope = ContextScope.USER_DEFINED) -> Context: ...
    def get_context(self, context_id: UUID) -> Context: ...
    def get_context_by_name(self, name: str) -> Optional[Context]: ...
    def delete_context(self, context_id: UUID) -> None: ...
    
    def add_participant(self, context_id: UUID, node_id: UUID) -> None: ...
    def remove_participant(self, context_id: UUID, node_id: UUID) -> None: ...
    def add_relation_to_context(self, context_id: UUID, relation_id: UUID) -> None: ...
    
    def get_contexts_for_node(self, node_id: UUID) -> list[Context]:
        """Find all contexts that include this node."""
        ...
    
    def get_contexts_for_relation(self, relation_id: UUID) -> list[Context]:
        """Find all contexts that include this relation."""
        ...
    
    def find_overlap(self, context_a_id: UUID, context_b_id: UUID) -> dict[str, list[UUID]]:
        """Find shared participants and relations between two contexts."""
        ...
```
