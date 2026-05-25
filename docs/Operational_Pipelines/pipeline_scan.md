# Scan Pipeline

Transforms a raw filesystem path into a fully populated `FileSystemRegistry`.

## Pipeline Definition

```
path → ValidateStartingPoint → CreateStartingPointNode → InitializeRegistry
     → TraverseDirectory → CreateNodes → WireRelationships → AssignLayers
     → [LoadContent] → ComputeLayerStats → [BuildPathRegistry] → [PersistRegistry]
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `ValidateStartingPoint` | Verify path exists, is readable, is a directory | `path: str` | `starting_point: str` |
| `CreateStartingPointNode` | Create the anchor node (depth=0) | `starting_point: str` | `starting_point_node: StartingPointNode` |
| `InitializeRegistry` | Create empty registry with starting point | `starting_point_node` | `registry: FileSystemRegistry` |
| `TraverseDirectory` | Walk filesystem tree, collect entries | `starting_point`, `config` | `entries: list[FileSystemEntry]` |
| `CreateNodes` | Create ContentNode/FolderNode for each entry | `entries`, `starting_point_node` | `nodes: list[FileSystemNode]` |
| `WireRelationships` | Set parent_id, children_ids, sibling_ids | `nodes` | `nodes` (wired) |
| `AssignLayers` | Add nodes to appropriate Layer by depth | `nodes` | `layers: dict[int, Layer]` |
| `LoadContent` (optional) | Load content for files (lazy/eager) | `content_nodes`, `config` | `content_nodes` (with content) |
| `ComputeLayerStats` | Compute file/folder counts, sizes per layer | `layers`, `nodes` | `layers` (with stats) |
| `BuildPathRegistry` (optional) | Create Path objects from node tree | `nodes` | `path_registry: PathRegistry` |
| `PersistRegistry` (optional) | Save registry to disk | `registry` | — |

## Pipeline Implementation

```python
class ScanPipeline(Pipeline):
    """
    Pipeline: path → FileSystemRegistry
    
    Stage implementations are injected based on scan config:
    - TraverseDirectory: BFS vs DFS processor
    - LoadContent: eager vs lazy vs skip
    - PersistRegistry: disk vs DB adapter
    """
    
    def build_stages(self, 
                     traverse_processor: Stage,
                     content_processor: Optional[Stage] = None,
                     persist_processor: Optional[Stage] = None,
                     path_builder: Optional[Stage] = None,
                     **kwargs) -> list[Stage]:
        
        stages: list[Stage] = [
            ValidateStartingPoint(),
            CreateStartingPointNode(),
            InitializeRegistry(),
            traverse_processor,        # Injected: BFSTraverse / DFSTraverse
        ]
        
        stages.append(CreateNodes())
        stages.append(WireRelationships())
        stages.append(AssignLayers())
        
        if content_processor:
            stages.append(content_processor)  # Injected: EagerContentLoader / LazyContentMarker
        
        stages.append(ComputeLayerStats())
        
        if path_builder:
            stages.append(path_builder)       # Injected: PathTreeBuilder
        
        if persist_processor:
            stages.append(persist_processor)  # Injected: DiskPersist / NoPersist
        
        return stages
```

## Injected Processing Units

| Stage | Default Unit | Alternative Units |
|-------|-------------|-------------------|
| TraverseDirectory | `BFSTraverseProcessor` | `DFSTraverseProcessor` |
| LoadContent | `LazyContentMarker` | `EagerContentLoader`, `NoContentProcessor` |
| PersistRegistry | `NoPersistProcessor` | `DiskPersistProcessor` |
| BuildPathRegistry | — | `PathTreeBuilder` |

## Data Flow

```
StageContext.data accumulation:
  1. ValidateStartingPoint → {"starting_point": "/path/to/root"}
  2. CreateStartingPointNode → {..., "starting_point_node": StartingPointNode(...)}
  3. InitializeRegistry → {..., "registry": FileSystemRegistry(...)}
  4. TraverseDirectory → {..., "entries": [FileSystemEntry(...), ...]}
   5. CreateNodes → {..., "nodes": [FileSystemNode(...), ...]}
   6. WireRelationships → (updates nodes in ctx.data["registry"])
   7. AssignLayers → (updates layers in ctx.data["registry"])
   8. LoadContent → (updates content_nodes with content)
  9. ComputeLayerStats → (updates layer stats)
  10. BuildPathRegistry → {..., "path_registry": PathRegistry(...)}
  11. PersistRegistry → (saves to disk)
```
