# Node Types

## FileSystemNode (Base)

FileSystemNode now links to `AbsolutePath` via `ASSOCIATED_WITH` relationship instead of carrying `absolute_path` as a string property.

```python
class FileSystemNode(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    name: str
    depth: int
    parent_id: Optional[UUID] = None
    children_ids: list[UUID] = []
    sibling_ids: list[UUID] = []
    
    # Composed semantic relations component
    semantic_relations: NodeSemanticRegistry = Field(default_factory=NodeSemanticRegistry)
    
    def get_relative_path(self, starting_point: "StartingPointNode") -> PurePath: ...
    def relative_to(self, other: "FileSystemNode", starting_point: "StartingPointNode") -> PurePath: ...
    def cross_platform_path(self, platform: OSPlatform) -> str: ...
    def get_parent_chain(self, registry: "FileSystemRegistry") -> list["FileSystemNode"]: ...
    def compute_relative_between(self, target: "FileSystemNode", registry: "FileSystemRegistry") -> PurePath: ...
```

## ContentNode

```python
class ContentNode(FileSystemNode):
    size: int = 0
    extension: str = ""
    modified_time: Optional[datetime] = None
    created_time: Optional[datetime] = None
    accessed_time: Optional[datetime] = None
    
    # Composed content component (lazy-loaded)
    content: Optional[Content] = None
```

## FolderNode

```python
class FolderNode(FileSystemNode):
    file_children: list[UUID] = []
    folder_children: list[UUID] = []
    
    def add_file_child(self, file_id: UUID) -> None: ...
    def add_folder_child(self, folder_id: UUID) -> None: ...
    def remove_child(self, child_id: UUID) -> None: ...
```

## StartingPointNode

```python
class StartingPointNode(FolderNode):
    """
    Specialized folder node that anchors all relative path calculations.
    This is the user-defined root/starting point of the scan.
    Depth is always 0 for this node.
    """
    depth: int = Field(default=0, frozen=True)
    state: NodeState = Field(default=NodeState.RECENTLY_UPDATED, frozen=False)
    original_name: Optional[str] = None  # Track if renamed
    
    def normalize_path(self) -> PurePath:
        """Normalize the absolute path for consistent relative computation."""
        ...
        
    def resolve_relative(self, absolute_path: str, platform: OSPlatform = OSPlatform.WINDOWS) -> PurePath:
        """
        Compute relative path from any absolute path.
        This is the fundamental operation of the system.
        """
        ...
```
