# Path Entity (NodeType.PATH — Primary)

Path is the **first-class node type** in the system (`NodeType.PATH`). Everything else relates to it — path awareness is foundational, not complementary.

## Design

Path has two concrete variants, both typed as `NodeType.PATH`:

- **AbsolutePath** — rooted, mandatory, single instance per file
- **RelativePath** — contextual, multiple instances allowed per file

### AbsolutePath

```python
class AbsolutePath(VersionedMixin):
    """
    Rooted, OS-native absolute path.
    Each FileSystemNode has exactly one AbsolutePath linked via ASSOCIATED_WITH.
    """
    id: UUID = Field(default_factory=uuid4)
    value: str                                # OS-native absolute path string (e.g., "C:\\Users\\src\\main.py")
    platform: OSPlatform = OSPlatform.WINDOWS
    depth: int = 0                            # Number of path components from root
    
    @property
    def pure_path(self) -> PurePath:
        return PurePath(self.value)
    
    def relative_to(self, other: "AbsolutePath") -> PurePath:
        """Compute relative path to another AbsolutePath."""
        return self.pure_path.relative_to(other.pure_path)
    
    def cross_platform(self, target_platform: OSPlatform) -> str:
        """Render this path for a different OS platform."""
        ...
```

### RelativePath

```python
class RelativePath(VersionedMixin):
    """
    Contextual relative path from a starting point.
    Multiple RelativePath instances can exist for the same file
    (e.g., one per starting point or scan context).
    """
    id: UUID = Field(default_factory=uuid4)
    folders: list[str] = []                   # Ordered list of directory parts
    depth: int                                # The layer this path belongs to
    
    def to_string(self, separator: str = "/") -> str:
        return separator.join(self.folders)
    
    def append_folder(self, folder_name: str) -> None:
        self.folders.append(folder_name)
        self.bump_version()
```

## Relationships

```
FileSystemNode --[ASSOCIATED_WITH]--> AbsolutePath (1:1, mandatory)
ContentNode    --[ASSOCIATED_WITH]--> AbsolutePath (1:1, inherited)
StartingPointNode --[ASSOCIATED_WITH]--> AbsolutePath (1:1, the anchor)
All other nodes MUST associate with an AbsolutePath
```

All relative path computation flows through the `ASSOCIATED_WITH` relationship:

```python
# Resolve absolute path for a node
def resolve_absolute_path(node: FileSystemNode, registry: FileSystemRegistry) -> str:
    # Walk ASSOCIATED_WITH relationship from node to AbsolutePath
    abs_path_node = registry.get_relation_target(node.id, RelationType.ASSOCIATED_WITH)
    return registry.get_absolute_path(abs_path_node).value
```

## Migration from Old Design

| Old Design | New Design |
|-----------|-----------|
| `FileSystemNode.absolute_path` (string property) | Removed. AbsolutePath is a separate node linked via ASSOCIATED_WITH |
| `Path.associated_file_id` (file pointed to path) | Removed. Path → ContentNode direction reversed; now ContentNode --[ASSOCIATED_WITH]--> AbsolutePath |
| `Path` as complementary entity | Path is now `NodeType.PATH`, a **primary** first-class node |
| `FileNode` | Renamed to `ContentNode` |
| `Path.file_index: dict[UUID, UUID]` (file_id → path_id) | Replaced by ASSOCIATED_WITH relationship traversal |
