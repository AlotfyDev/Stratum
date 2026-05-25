# Artifacts & Export Schemas

Artifacts are **read-only snapshots** of the system state, used for sharing, reporting, or visualization.

## Export Formats

```python
class ExportFormat(str, Enum):
    JSON = "json"           # Full registry dump
    GRAPHML = "graphml"     # Graph visualization format (Neo4j, Gephi compatible)
    CSV = "csv"             # Flat tabular export
    MARKDOWN = "markdown"   # Human-readable report
    PLANTUML = "plantuml"   # Diagram generation
    CUSTOM = "custom"       # User-defined template
```

## Artifact Registry

```python
class ArtifactRegistry(BaseModel):
    """
    Manages exported artifacts.
    Does NOT modify the main registry - read-only snapshots.
    """
    artifacts: dict[UUID, ExportArtifact] = {}
    
    def create_artifact(self, registry: FileSystemRegistry, format: ExportFormat, options: dict[str, Any]) -> UUID: ...
    def get_artifact(self, artifact_id: UUID) -> ExportArtifact: ...
    def delete_artifact(self, artifact_id: UUID) -> None: ...
    def list_artifacts(self) -> list[dict[str, Any]]: ...
```

## Export Schemas

**JSON Export Schema:**
```json
{
  "version": "1.0",
  "exported_at": "2026-05-18T10:00:00Z",
  "starting_point": "/path/to/root",
  "summary": {
    "total_files": 1500,
    "total_folders": 200,
    "total_layers": 5,
    "total_contexts": 3,
    "total_relations": 45
  },
  "layers": [...],
  "nodes": [...],
  "relations": [...],
  "contexts": [...]
}
```

**GraphML Export Schema** (for visualization tools):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<graphml>
  <key id="depth" for="node" attr.name="depth" attr.type="int"/>
  <key id="state" for="node" attr.name="state" attr.type="string"/>
  <key id="relation_type" for="edge" attr.name="type" attr.type="string"/>
  <graph id="fs_graph" edgedefault="directed">
    <node id="uuid-1">
      <data key="depth">0</data>
      <data key="state">created</data>
    </node>
    <edge source="uuid-1" target="uuid-2">
      <data key="relation_type">depends_on</data>
    </edge>
  </graph>
</graphml>
```

**Markdown Report Schema:**
```markdown
# File System Analysis Report

**Starting Point**: /path/to/root
**Generated**: 2026-05-18

## Summary
| Metric | Count |
|--------|-------|
| Files | 1,500 |
| Folders | 200 |
| Layers | 5 |

## Layer Distribution
| Depth | Files | Folders | Total Size |
|-------|-------|---------|------------|
| 0 | 10 | 5 | 10 MB |
| 1 | 150 | 30 | 100 MB |

## Top Contexts
1. **Backend API** (45 participants, 12 relations)
2. **Frontend Components** (30 participants, 8 relations)
```
