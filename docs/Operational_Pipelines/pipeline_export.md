# Export Pipeline

Creates read-only snapshots of registry state in various formats.

## Pipeline Definition

```
snapshot_registry → compute_summary → serialize_data → [apply_transform] → write_output → register_artifact
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `SnapshotRegistry` | Create immutable snapshot | `registry` | `snapshot: RegistrySnapshot` |
| `ComputeSummary` | Generate summary statistics | `snapshot` | `summary: ExportSummary` |
| `SerializeData` | Convert snapshot to format-specific structure | `snapshot`, `format` | `serialized_data` |
| `ApplyTransform` (optional) | Apply format-specific transforms | `serialized_data` | `transformed_data` |
| `WriteOutput` | Write to file/stream | `transformed_data`, `output_path` | `output_location: str` |
| `RegisterArtifact` | Register export in ArtifactRegistry | `output_location`, `metadata` | `artifact_id: UUID` |

## Pipeline Implementation

```python
class ExportPipeline(Pipeline):
    """
    Pipeline: registry → snapshot → serialize → write → register
    """
    
    def build_stages(self,
                     serializer: Stage,
                     transform_processor: Optional[Stage] = None,
                     **kwargs) -> list[Stage]:
        
        stages: list[Stage] = [
            SnapshotRegistry(),
            ComputeSummary(),
            serializer,                # Injected: JsonSerializer / GraphMLSerializer / CsvSerializer / MarkdownSerializer
        ]
        
        if transform_processor:
            stages.append(transform_processor)
        
        stages.extend([
            WriteOutput(),
            RegisterArtifact(),
        ])
        
        return stages
```

## Injected Processing Units

| Serializer | Format | Use Case |
|-----------|--------|----------|
| `JsonSerializer` | JSON | Full registry dump, API consumption |
| `GraphMLSerializer` | GraphML | Graph visualization (Gephi, Neo4j) |
| `CsvSerializer` | CSV | Tabular analysis, spreadsheet import |
| `MarkdownSerializer` | Markdown | Human-readable reports |
| `PlantUMLSerializer` | PlantUML | Diagram generation |

## Read-Only Guarantee

- Snapshot is **immutable** — no mutation of source registry
- Concurrent queries/mutations continue on source registry during export
- Export is a point-in-time freeze

## Data Flow

```
StageContext.data accumulation:
  1. SnapshotRegistry → {"snapshot": RegistrySnapshot(...)}
  2. ComputeSummary → {..., "summary": {"total_files": N, "total_folders": N, ...}}
  3. SerializeData → {..., "serialized_data": dict/str/XML/...}
  4. ApplyTransform → {..., "transformed_data": ...}
  5. WriteOutput → {..., "output_location": "/path/to/export.json"}
  6. RegisterArtifact → (creates ExportArtifact in ArtifactRegistry)
```
