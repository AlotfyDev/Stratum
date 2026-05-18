# File System Layered Graph - Architecture Specification

## 1. Overview

A Python-based file system analyzer that builds a layered graph representation of directory structures using Pydantic data structures for validation, serialization, and cross-platform compatibility.

## 2. Core Concepts

### 2.1 Layer (كيان مستقل)
Each depth level in the file system is represented as an independent `Layer` entity containing:
- Depth index
- File/folder counts
- Total size metrics
- Node references
- Extensible insights dictionary

### 2.2 Node Types
- **FileNode**: Represents a file with metadata (size, extension, timestamps)
- **FolderNode**: Represents a directory with child references

### 2.3 Navigation Structure
Every node maintains:
- `parent_id` → Single parent reference (forms parent chain / linked list)
- `children_ids` → Direct children
- `sibling_ids` → Same-depth siblings under same parent

## 3. Data Structures

### 3.1 Layer
```python
class Layer(BaseModel):
    depth: int
    name: str
    file_count: int = 0
    folder_count: int = 0
    total_size: int = 0
    node_ids: list[UUID] = []
    insights: dict[str, Any] = {}
    
    def compute_stats(self, registry: "FileSystemRegistry") -> dict[str, Any]
    def add_insight(self, key: str, value: Any) -> None
```

### 3.2 FileSystemNode (Base)
```python
class FileSystemNode(BaseModel):
    id: UUID
    name: str
    absolute_path: PurePath
    depth: int
    parent_id: Optional[UUID] = None
    children_ids: list[UUID] = []
    sibling_ids: list[UUID] = []
    
    def get_relative_path(self) -> PurePath
    def relative_to(self, other: "FileSystemNode") -> PurePath
    def cross_platform_path(self, os_type: str) -> str
    def get_parent_chain(self) -> list[UUID]
```

### 3.3 FileNode / FolderNode
```python
class FileNode(FileSystemNode):
    size: int = 0
    extension: str = ""
    modified_time: Optional[datetime] = None
    created_time: Optional[datetime] = None

class FolderNode(FileSystemNode):
    file_children: list[UUID] = []
    folder_children: list[UUID] = []
```

### 3.4 FileSystemRegistry
```python
class FileSystemRegistry(BaseModel):
    nodes: dict[UUID, FileSystemNode] = {}
    layers: dict[int, Layer] = {}
    root_path: PurePath
    
    def add_node(self, node: FileSystemNode) -> None
    def get_layer(self, depth: int) -> Layer
    def compute_relative_between(self, node_a: UUID, node_b: UUID) -> PurePath
    def get_insights(self) -> dict[str, Any]
```

## 4. Cross-Platform Path Handling

- Store paths as `pathlib.PurePath` (OS-agnostic)
- Convert using `PureWindowsPath` / `PurePosixPath`
- `cross_platform_path(os_type: str)` method for rendering

## 5. Insights & Analytics

Layer-based analytics:
- Files per layer
- Average folder depth
- Largest layers by size/count
- Orphan detection
- Depth distribution histogram

## 6. Configuration

```python
@dataclass
class ScanConfig:
    root_path: str
    max_depth: Optional[int] = None
    include_hidden: bool = False
    follow_symlinks: bool = False
    extensions_filter: Optional[list[str]] = None
```

## 7. Module Structure

```
src/
├── models/
│   ├── layer.py
│   ├── nodes.py
│   └── registry.py
├── scanner.py
├── path_utils.py
└── insights.py
```
