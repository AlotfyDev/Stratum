# Cross-Pipeline Connectors — Architecture Spec

## 1. The Problem: Three Pipelines, One System

Currently, the 3 pipelines (Path, Content, Taxonomy) are implicitly sequenced but have no formal
cross-pipeline contract. Each pipeline:
- Has its own `run()` logic
- Produces its own output in Kuzu
- Has no explicit "I depend on X" declaration

The existing `IngestionPipeline` (`adapters/pipelines/content.py`) runs stages in a fixed order.
`TaxonomyIngestionPipeline` (`adapters/pipelines/taxonomy.py`) runs independently. Neither declares
what it requires before it can run or what it provides after completion.

This spec makes the cross-pipeline contracts explicit and introduces **Cross-Pipeline Connectors**
as a first-class architectural concept — separating *what* each pipeline does from *how* they
interoperate.

## 2. Architectural Layers (3-tier)

```
Pipeline Internals (reusable — never change)
├── PathPipeline:      os.scandir() → Path nodes in Kuzu
├── ContentPipeline:   file content → ContentNodes in Kuzu
└── TaxonomyPipeline:  domain taxonomy → TaxonomyGraph

Cross-Pipeline Connectors (pluggable — define HOW pipelines connect)
├── StratumBinding:    Path → Content → Taxonomy (Stratum-specific)
├── ExternalBinding:   [External Taxonomy] → Content Pipeline + custom stages
└── FilterBinding:     Path → Content (filtered by path type/extension)

Project Bindings (orchestration — instantiation)
├── StratumOrchestrator:  StratumBinding + pipeline config
├── ExternalOrchestrator: ExternalBinding + custom loader
└── each project defines its own binding
```

## 3. Pipeline Contract Interface

Each pipeline exposes:

```python
class PipelineContract(ABC):
    """The public interface every pipeline must expose for connectors."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def run(self, payload: dict) -> PipelineResult: ...

    @property
    @abstractmethod
    def input_schema(self) -> dict[str, type]: ...

    @property
    @abstractmethod
    def output_schema(self) -> dict[str, type]: ...

    @property
    @abstractmethod
    def requires(self) -> list[str]: ...
        """List of what this pipeline needs before it can run.
        e.g. ['path_nodes', 'content_nodes']"""

    @property
    @abstractmethod
    def provides(self) -> list[str]: ...
        """List of what this pipeline produces.
        e.g. ['path_nodes', 'content_artifacts']"""


@dataclass
class PipelineResult:
    success: bool
    metrics: dict[str, int]  # nodes_created, nodes_updated, etc.
    errors: list[str]
    duration: float
```

## 4. Cross-Pipeline Connector Interface

```python
class CrossPipelineConnector(ABC):
    """Defines how two or more pipelines connect.

    A connector is NOT a pipeline. It orchestrates pipelines.
    """

    @abstractmethod
    def connect(self) -> None:
        """Validate that pipelines can connect (dependency check)."""

    @abstractmethod
    def run(self, payload: dict) -> PipelineResult:
        """Run the pipelines in the right order for this connector."""

    @property
    @abstractmethod
    def pipeline_order(self) -> list[str]: ...
```

## 5. StratumBinding (default connector)

```
StratumBinding pipeline_order:
    1. PathPipeline     — scan filesystem, create path nodes
    2. ContentPipeline  — read files, create content nodes
    3. TaxonomyPipeline — build/update taxonomy graph

Data flow:
    PathPipeline.run() → payload["path_artifacts"] → NodeCacheStore
                    ↓
    ContentPipeline.run() → payload["content_artifacts"] → Kuzu
                    ↓
    TaxonomyPipeline.run() → NodeCacheStore.refresh() → Kuzu

Kuzu DB: same DB for all 3 (path + content + taxonomy tables)
FAISS index: same index for all 3 (all vectors in one index)
Cache: shared NodeCacheStore among all 3
```

## 6. ExternalBinding (for external projects)

```
ExternalBinding pipeline_order:
    1. [External] Load taxonomy into Kuzu (not a Stratum pipeline)
    2. ContentPipeline   — read files, create content nodes
    3. [Optional] CustomStage — extend content with taxonomy data

Data flow:
    External taxonomy → Kuzu (via custom loader)
                    ↓
    ContentPipeline.run() → payload["content_artifacts"] → Kuzu
    [content_nodes link to external taxonomy nodes via ASSOCIATED_WITH]
                    ↓
    [Optional] External custom stages

Differences from StratumBinding:
    - No PathPipeline
    - Taxonomy nodes already exist (external)
    - ContentNode.ASSOCIATED_WITH → external AbsolutePath
    - Custom stages can be injected between ContentPipeline stages
```

## 7. Stage Extension Points in ContentPipeline

For external projects that need more detail in content stages:

```python
class ContentPipeline(Pipeline):
    def __init__(self, ..., custom_stages: list[Stage] | None = None):
        stages = [
            LoadStage(...),
            ParseAndCollectStage(...),
        ]
        if custom_stages:
            stages.extend(custom_stages)  # injected after parsing
        stages += [
            EmbedStage(...),
            GraphStorageStage(...),
            VectorIndexStage(...),
        ]
        super().__init__(stages)
```

Extension points:
- **After ParseAndCollect** — add custom analysis stages (e.g., dependency analysis, AST metrics)
- **Before GraphStorage** — add enrichment stages (e.g., tag content with taxonomy)

## 8. Impact Analysis: Pipeline Internals Changes

| Component | Changes needed | Reason |
|-----------|---------------|--------|
| `Pipeline` ABC | Add `input_schema`, `output_schema`, `requires`, `provides` | Enables contract checking |
| `PipelineResult` | Promote from inline to first-class dataclass | Consistent return type |
| `ContentPipeline` | Accept `custom_stages` parameter | Extension point for external projects |
| `PathPipeline` | (New) implement PipelineContract | Will be built as Pipeline |
| `TaxonomyPipeline` | Minor: ensure `requires = ["path_nodes"]` | Depends on Path pipeline |

## 9. Impact Analysis: No Changes Needed

| Component | Reason |
|-----------|--------|
| Individual Stages | Stages don't care about pipeline order — they process payload |
| ProcessingUnit | Same — payload in, payload out |
| Kuzu schema | Same tables, same relationships |
| Cache stores | Same stores, shared across pipelines |
| Parsers | Same — parse file content into ParsedArtifact |
| Adapter interfaces | Same — EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter |

## 10. Project Bindings (examples)

### StratumOrchestrator

```python
class StratumOrchestrator:
    """Full Stratum system: Path → Content → Taxonomy."""

    def __init__(self, root_dir: str, ...):
        self.path = PathPipeline(root_dir, ...)
        self.content = ContentPipeline(...)
        self.taxonomy = TaxonomyIngestionPipeline(...)
        self.connector = StratumBinding(
            pipelines=[self.path, self.content, self.taxonomy]
        )

    def run(self):
        return self.connector.run({"source": self.root_dir})
```

### ExternalToolOrchestrator

```python
class ExternalToolOrchestrator:
    """External project: brings taxonomy, uses ContentPipeline + custom stage."""

    def __init__(self, taxonomy_loader, custom_stage, ...):
        self.taxonomy_loader = taxonomy_loader  # external
        self.content = ContentPipeline(
            ...,
            custom_stages=[custom_stage]  # injected
        )

    def run(self, source_dir: str):
        # 1. Load external taxonomy into Kuzu
        self.taxonomy_loader.load()
        # 2. Run content pipeline (skips Path + Taxonomy)
        return self.content.run({"source": source_dir})
```

## 11. Migration Path

| Phase | What | Impact |
|-------|------|--------|
| Phase 1 | Add PipelineContract ABC + PipelineResult | No behavioral change — just interface definition |
| Phase 2 | Build StratumBinding connector | Formalizes existing sequence |
| Phase 3 | Add `custom_stages` to ContentPipeline | Zero breakage — None by default |
| Phase 4 | Build ExternalBinding + example | Validates architecture with real use case |

## 12. File Manifest

| File | Phase | Purpose |
|------|-------|---------|
| `adapters/pipeline.py` | 1 | Add PipelineContract ABC + PipelineResult dataclass |
| `adapters/pipelines/connectors/__init__.py` | 2 | CrossPipelineConnector ABC |
| `adapters/pipelines/connectors/stratum_binding.py` | 2 | StratumBinding (Path→Content→Taxonomy) |
| `adapters/pipelines/connectors/external_binding.py` | 4 | ExternalBinding (External→Content) |
| `adapters/pipelines/content.py` | 3 | Add `custom_stages` parameter |
| `adapters/path/` | 2 | PathPipeline implementation |

## 13. Open Questions

- Should PipelineContract be a separate ABC or merged into the existing Pipeline ABC?
- Should connectors live in `adapters/pipelines/connectors/` or a separate `adapters/connectors/`?
- How does CacheManager interact with connectors? (shared singleton, or per-pipeline?)
- Do we need PipelineResult in all pipelines, or just at the connector level?
