# File System Layered Graph - Architecture Specification

## 1. Overview

A Python-based file system analyzer that builds a layered graph representation of directory structures using Pydantic data structures for validation, serialization, and cross-platform compatibility.

Architecture Pattern: **Flat Registry + Pointers/References/IDs**

## 2. Core Concepts

### 2.1 Layer (كيان مستقل)
Each depth level in the file system is represented as an independent `Layer` entity containing:
- Depth index
- File/folder counts
- Total size metrics
- Node references (IDs)
- Extensible insights dictionary
- Version & state tracking

### 2.2 StartingPoint (نقطة البداية)
A specialized folder entity that serves as:
- The anchor for all relative path calculations
- Depth = 0 reference point
- The root of the scan operation
- Inherits from `FolderNode` with special semantics

### 2.3 Node Types
- **FileNode**: Represents a file with metadata (size, extension, timestamps)
- **FolderNode**: Represents a directory with child references
- **StartingPointNode**: Specialized folder, basis for relative path computation

### 2.4 Navigation Structure
Every node maintains:
- `parent_id` → Single parent reference (forms parent chain / linked list)
- `children_ids` → Direct children
- `sibling_ids` → Same-depth siblings under same parent

### 2.5 Version & State Tracking
Every entity (FileNode, FolderNode, Layer, StartingPointNode) carries:
- `version: int` - Incremented on each mutation
- `state: NodeState` - Lifecycle state enum
- `last_modified: datetime` - Track when state/version changed

## 3. Data Structures

### 3.1 Enums

```python
class NodeState(str, Enum):
    CREATED = "created"
    RECENTLY_UPDATED = "recently_updated"
    RENAMED = "renamed"
    DELETED = "deleted"
    MOVED = "moved"
    UNCHANGED = "unchanged"

class OSPlatform(str, Enum):
    WINDOWS = "windows"
    POSIX = "posix"
    MACOS = "macos"
```

### 3.2 VersionedMixin

```python
class VersionedMixin(BaseModel):
    version: int = 1
    state: NodeState = NodeState.CREATED
    last_modified: datetime = Field(default_factory=datetime.now)
    
    def bump_version(self, reason: str = "") -> None:
        """Increment version and update timestamp."""
        self.version += 1
        self.last_modified = datetime.now()
        
    def mark_state(self, state: NodeState) -> None:
        """Transition to a new state."""
        self.state = state
        self.bump_version()
```

### 3.3 Layer (كيان مستقل)

```python
class Layer(VersionedMixin):
    depth: int
    name: str
    file_count: int = 0
    folder_count: int = 0
    total_size: int = 0
    node_ids: list[UUID] = []
    insights: dict[str, Any] = {}
    
    def compute_stats(self, registry: "FileSystemRegistry") -> dict[str, Any]: ...
    def add_insight(self, key: str, value: Any) -> None: ...
    def add_node(self, node_id: UUID) -> None: ...
    def remove_node(self, node_id: UUID) -> None: ...
```

### 3.4 FileSystemNode (Base)

```python
class FileSystemNode(VersionedMixin):
    id: UUID = Field(default_factory=uuid4)
    name: str
    absolute_path: str
    depth: int
    parent_id: Optional[UUID] = None
    children_ids: list[UUID] = []
    sibling_ids: list[UUID] = []
    
    def get_relative_path(self, starting_point: "StartingPointNode") -> PurePath: ...
    def relative_to(self, other: "FileSystemNode", starting_point: "StartingPointNode") -> PurePath: ...
    def cross_platform_path(self, platform: OSPlatform) -> str: ...
    def get_parent_chain(self, registry: "FileSystemRegistry") -> list["FileSystemNode"]: ...
    def compute_relative_between(self, target: "FileSystemNode", registry: "FileSystemRegistry") -> PurePath: ...
```

### 3.5 FileNode

```python
class FileNode(FileSystemNode):
    size: int = 0
    extension: str = ""
    modified_time: Optional[datetime] = None
    created_time: Optional[datetime] = None
    accessed_time: Optional[datetime] = None
```

### 3.6 FolderNode

```python
class FolderNode(FileSystemNode):
    file_children: list[UUID] = []
    folder_children: list[UUID] = []
    
    def add_file_child(self, file_id: UUID) -> None: ...
    def add_folder_child(self, folder_id: UUID) -> None: ...
    def remove_child(self, child_id: UUID) -> None: ...
```

### 3.7 StartingPointNode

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

### 3.8 FileSystemRegistry (Flat Registry + Pointers)

```python
class FileSystemRegistry(BaseModel):
    nodes: dict[UUID, FileSystemNode] = {}
    layers: dict[int, Layer] = {}
    starting_point: StartingPointNode
    file_nodes: dict[UUID, FileNode] = {}
    folder_nodes: dict[UUID, FolderNode] = {}
    
    def add_node(self, node: FileSystemNode) -> None:
        """Add node to registry, update parent/layer references."""
        self.nodes[node.id] = node
        if isinstance(node, FileNode):
            self.file_nodes[node.id] = node
        elif isinstance(node, FolderNode):
            self.folder_nodes[node.id] = node
        self._update_layer(node)
        
    def get_node(self, node_id: UUID) -> FileSystemNode: ...
    def get_layer(self, depth: int) -> Layer: ...
    def get_nodes_at_depth(self, depth: int) -> list[FileSystemNode]: ...
    
    def compute_relative_between(self, source_id: UUID, target_id: UUID) -> PurePath:
        """
        Compute relative path between ANY two nodes.
        Uses absolute paths as ground truth.
        """
        source = self.get_node(source_id)
        target = self.get_node(target_id)
        return target.absolute_path.relative_to(source.absolute_path)
    
    def compute_relative_from_starting_point(self, node_id: UUID) -> PurePath:
        """Compute relative path from starting point to node."""
        node = self.get_node(node_id)
        return node.absolute_path.relative_to(self.starting_point.absolute_path)
    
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

## 4. Cross-Platform Path Handling

- Store `absolute_path` as string (OS-native from scan)
- Convert to `PurePath` for computation
- `cross_platform_path(platform: OSPlatform)` renders for any target OS
- `PureWindowsPath` / `PurePosixPath` for conversion

## 5. Relative Path Computation

### Core Operations:
1. **From StartingPoint**: `node.relative_to(starting_point)`
2. **Between Any Two Nodes**: `node_a.compute_relative_between(node_b)`
3. **From Absolute Path**: `starting_point.resolve_relative(absolute_path)`

All operations use absolute paths as ground truth, computed via `pathlib.PurePath.relative_to()`.

## 6. Insights & Analytics

### Layer-based:
- Files/folders per layer
- Average folder depth
- Largest layers by size/count
- Depth distribution histogram

### Node-based:
- State distribution (created, updated, renamed, deleted)
- Version hotspots (frequently changed nodes)
- Orphan detection

### Global:
- Total nodes per type
- Tree balance metrics
- Path length statistics

## 7. Configuration

```python
class ScanConfig(BaseModel):
    starting_point: str  # Absolute path to scan root
    max_depth: Optional[int] = None
    include_hidden: bool = False
    follow_symlinks: bool = False
    extensions_filter: Optional[list[str]] = None
    platform: OSPlatform = OSPlatform.WINDOWS
```

## 8. Module Structure

```
src/
├── models/
│   ├── enums.py          # NodeState, OSPlatform
│   ├── mixins.py         # VersionedMixin
│   ├── layer.py          # Layer
│   ├── nodes.py          # FileSystemNode, FileNode, FolderNode
│   ├── starting_point.py # StartingPointNode
│   └── registry.py       # FileSystemRegistry
├── scanner.py            # FileSystemScanner
├── path_utils.py         # Cross-platform path utilities
└── insights.py           # Analytics engine
```

## 9. State Machine Flow

```
CREATED → RECENTLY_UPDATED → RENAMED → DELETED
                ↓
            UNCHANGED (stable)
                ↓
        RECENTLY_UPDATED (on modification)
```
