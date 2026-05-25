# Overview & Core Concepts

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
- **ContentNode**: Represents a content-bearing file with metadata (size, extension, timestamps)
- **FolderNode**: Represents a directory with child references
- **StartingPointNode**: Specialized folder, basis for relative path computation
- **Path**: First-class `NodeType.PATH` entity with `AbsolutePath` and `RelativePath` concrete types

### 2.4 Navigation Structure
Every node maintains:
- `parent_id` → Single parent reference (forms parent chain / linked list)
- `children_ids` → Direct children
- `sibling_ids` → Same-depth siblings under same parent

### 2.5 Version & State Tracking
Every entity (ContentNode, FolderNode, Layer, StartingPointNode, Path) carries:
- `version: int` - Incremented on each mutation
- `state: NodeState` - Lifecycle state enum
- `last_modified: datetime` - Track when state/version changed
