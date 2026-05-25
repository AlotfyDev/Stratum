# FileSystemRegistry

The central flat registry that holds all nodes, layers, and sub-registries using pointers/IDs.

```python
class FileSystemRegistry(BaseModel):
    nodes: dict[UUID, FileSystemNode] = {}
    layers: dict[int, Layer] = {}
    starting_point: StartingPointNode
    content_nodes: dict[UUID, ContentNode] = {}
    folder_nodes: dict[UUID, FolderNode] = {}
    
    # System-owned registries
    semantic_relations: SemanticRelationRegistry = Field(default_factory=SemanticRelationRegistry)
    contexts: ContextRegistry = Field(default_factory=ContextRegistry)
    
    def add_node(self, node: FileSystemNode) -> None:
        """Add node to registry, update parent/layer references."""
        self.nodes[node.id] = node
        if isinstance(node, ContentNode):
            self.content_nodes[node.id] = node
        elif isinstance(node, FolderNode):
            self.folder_nodes[node.id] = node
        self._update_layer(node)
        
    def get_node(self, node_id: UUID) -> FileSystemNode: ...
    def get_layer(self, depth: int) -> Layer: ...
    def get_nodes_at_depth(self, depth: int) -> list[FileSystemNode]: ...
    
    def compute_relative_between(self, source_id: UUID, target_id: UUID) -> PurePath:
        """
        Compute relative path between ANY two nodes.
        Uses AbsolutePath nodes linked via ASSOCIATED_WITH relationship.
        """
        source = self.get_node(source_id)
        target = self.get_node(target_id)
        source_path = self._get_absolute_path(source)
        target_path = self._get_absolute_path(target)
        return PurePath(target_path).relative_to(PurePath(source_path))
    
    def compute_relative_from_starting_point(self, node_id: UUID) -> PurePath:
        """Compute relative path from starting point to node."""
        node = self.get_node(node_id)
        starting_point_path = self._get_absolute_path(self.starting_point)
        node_path = self._get_absolute_path(node)
        return PurePath(node_path).relative_to(PurePath(starting_point_path))
    
    def _get_absolute_path(self, node: FileSystemNode) -> str:
        """Resolve absolute path via ASSOCIATED_WITH relationship to AbsolutePath."""
        ...
    
    def get_insights(self) -> dict[str, Any]:
        """Aggregate insights from all layers and nodes."""
        ...
    
    def mark_deleted(self, node_id: UUID) -> None:
        """Soft-delete: mark node state as DELETED, bump version."""
        node = self.get_node(node_id)
        node.mark_state(NodeState.DELETED)
        
    def mark_renamed(self, node_id: UUID, new_name: str) -> None:
        """Mark node as renamed, update name, bump version."""
        node = self.get_node(node_id)
        node.name = new_name
        node.mark_state(NodeState.RENAMED)
    
    def _update_layer(self, node: FileSystemNode) -> None:
        """Add node to appropriate layer, update layer stats."""
        layer = self.layers.get(node.depth) or Layer(depth=node.depth, name=f"Layer-{node.depth}")
        layer.add_node(node.id)
        self.layers[node.depth] = layer
```
