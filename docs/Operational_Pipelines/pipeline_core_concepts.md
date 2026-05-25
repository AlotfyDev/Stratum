# Pipeline Core Concepts

All system flows are modeled as **Abstract Pipelines** composed of **Abstract Stages**. Concrete processing units implement stage contracts.

## Hierarchy

```
Pipeline = ordered sequence of Stage
Stage    = contract that ProcessingUnit fulfills
ProcessingUnit = concrete implementation of one or more Stage contracts
```

```
┌─────────────────────────────────────────────────────────┐
│                    ABSTRACT PIPELINE                     │
│                                                          │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐           │
│  │ Stage A  │───▶│ Stage B  │───▶│ Stage C  │           │
│  │(contract)│    │(contract)│    │(contract)│           │
│  └──────────┘    └──────────┘    └──────────┘           │
│       │               │               │                  │
│       ▼               ▼               ▼                  │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐           │
│  │ Unit A1  │    │ Unit B1  │    │ Unit C1  │  (default)│
│  │ Unit A2  │    │ Unit B2  │    │ Unit C2  │  (alt)    │
│  └──────────┘    └──────────┘    └──────────┘           │
└─────────────────────────────────────────────────────────┘
```

## Abstract Base: Stage

```python
class StageContext(BaseModel):
    """
    Shared context passed through all stages in a pipeline.
    Each stage can read from and write to this context.
    """
    pipeline_id: UUID = Field(default_factory=uuid4)
    status: PipelineStatus = PipelineStatus.RUNNING
    metadata: dict[str, Any] = {}
    errors: list[str] = []
    started_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    
    # Generic data slot — stages put results here
    data: dict[str, Any] = {}
    
    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
    
    def has(self, key: str) -> bool:
        return key in self.data
    
    def fail(self, error: str) -> None:
        self.errors.append(error)
        self.status = PipelineStatus.FAILED

class PipelineStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    PAUSED = "paused"

class StageOutcome(str, Enum):
    CONTINUE = "continue"    # Proceed to next stage
    SKIP = "skip"            # Skip next stage(s)
    ABORT = "abort"          # Stop pipeline
    REPEAT = "repeat"        # Re-execute current stage

class StageResult(BaseModel):
    outcome: StageOutcome
    data: dict[str, Any] = {}
    message: str = ""

class Stage(ABC):
    """
    Abstract contract for a single pipeline stage.
    
    Each stage receives a StageContext, performs its work,
    returns a StageResult that controls pipeline flow.
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable stage name."""
        ...
    
    @property
    def is_optional(self) -> bool:
        """If True, pipeline continues even if this stage fails."""
        return False
    
    @abstractmethod
    def execute(self, ctx: StageContext) -> StageResult:
        """
        Execute stage logic.
        Read from ctx.data for input.
        Write to ctx.data for output.
        Return StageResult to control flow.
        """
        ...
    
    def on_success(self, ctx: StageContext) -> None:
        """Hook called after successful execution."""
        pass
    
    def on_failure(self, ctx: StageContext, error: Exception) -> None:
        """Hook called after failed execution."""
        pass
```

## Abstract Base: Pipeline

```python
class PipelineConfig(BaseModel):
    """Configuration for pipeline execution."""
    stages: list[Stage]
    max_retries: int = 0
    retry_delay_seconds: float = 1.0
    stop_on_first_failure: bool = True
    on_complete: Optional[Callable[[StageContext], None]] = None
    on_failure: Optional[Callable[[StageContext], None]] = None

class Pipeline(ABC):
    """
    Abstract pipeline: ordered execution of Stage contracts.
    
    Subclasses define the stage sequence via `build_stages()`.
    Concrete processing units are injected at runtime.
    """
    
    @abstractmethod
    def build_stages(self, **kwargs) -> list[Stage]:
        """
        Build the stage sequence for this pipeline.
        Concrete implementations are injected here.
        """
        ...
    
    def execute(self, config: PipelineConfig, **kwargs) -> StageContext:
        """
        Execute all stages in order.
        Returns the final StageContext with results.
        """
        stages = self.build_stages(**kwargs)
        ctx = StageContext()
        
        for stage in stages:
            if ctx.status == PipelineStatus.FAILED and config.stop_on_first_failure:
                if not stage.is_optional:
                    break
                ctx.status = PipelineStatus.SKIPPED
                continue
            
            try:
                result = stage.execute(ctx)
                
                if result.outcome == StageOutcome.CONTINUE:
                    ctx.data.update(result.data)
                    stage.on_success(ctx)
                elif result.outcome == StageOutcome.ABORT:
                    ctx.status = PipelineStatus.FAILED
                    break
                elif result.outcome == StageOutcome.SKIP:
                    continue
                elif result.outcome == StageOutcome.REPEAT:
                    # Re-execute current stage (with retry limit)
                    ...
                
            except Exception as e:
                stage.on_failure(ctx, e)
                if not stage.is_optional:
                    ctx.fail(str(e))
                    if config.on_failure:
                        config.on_failure(ctx)
                    break
        
        ctx.completed_at = datetime.now()
        ctx.status = ctx.status or PipelineStatus.COMPLETED
        
        if config.on_complete:
            config.on_complete(ctx)
        
        return ctx
```

## Pipeline Registry

```python
class PipelineRegistry(BaseModel):
    """
    Central registry for all pipeline definitions.
    Enables pipeline composition, monitoring, and replay.
    """
    pipelines: dict[str, type[Pipeline]] = {
        "scan": ScanPipeline,
        "diff": DiffPipeline,
        "query": QueryPipeline,
        "mutation": MutationPipeline,
        "embedding": EmbeddingPipeline,
        "semantic_discovery": SemanticDiscoveryPipeline,
        "persistence_sync": PersistenceSyncPipeline,
        "export": ExportPipeline,
    }
    execution_history: list[PipelineExecutionRecord] = []
    
    def register_pipeline(self, name: str, pipeline_class: type[Pipeline]) -> None: ...
    def get_pipeline(self, name: str) -> type[Pipeline]: ...
    def execute(self, name: str, config: PipelineConfig, **kwargs) -> StageContext: ...
    def get_history(self, name: str, limit: int = 10) -> list[PipelineExecutionRecord]: ...

class PipelineExecutionRecord(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    pipeline_name: str
    config: PipelineConfig
    started_at: datetime
    completed_at: Optional[datetime]
    status: PipelineStatus
    stage_results: list[dict[str, Any]]
    total_duration_seconds: float = 0
```

## Processing Unit Registry

```python
class ProcessingUnitRegistry:
    """
    Registry of all concrete processing unit implementations.
    Used to look up and inject the right unit into pipeline stages.
    """
    
    # === SCAN PIPELINE UNITS ===
    traverse_processors: dict[str, Stage] = {
        "bfs": BFSTraverseProcessor(),
        "dfs": DFSTraverseProcessor(),
    }
    content_processors: dict[str, Stage] = {
        "eager": EagerContentLoader(),
        "lazy": LazyContentMarker(),
        "skip": NoContentProcessor(),
    }
    persist_processors: dict[str, Stage] = {
        "disk": DiskPersistProcessor(),
        "none": NoPersistProcessor(),
    }
    
    # === DIFF PIPELINE UNITS ===
    load_processors: dict[str, Stage] = {
        "disk": DiskLoadProcessor(),
        "none": NoLoadProcessor(),
    }
    rescan_processors: dict[str, Stage] = {
        "quick": QuickScanProcessor(),
        "full": FullScanProcessor(),
    }
    
    # === QUERY PIPELINE UNITS ===
    query_parsers: dict[str, Stage] = {
        "layer": LayerQueryParser(),
        "node": NodeQueryParser(),
        "context": ContextQueryParser(),
        "relation": RelationQueryParser(),
    }
    data_fetchers: dict[str, Stage] = {
        "node": NodeDataFetcher(),
        "relation": RelationDataFetcher(),
        "context": ContextDataFetcher(),
    }
    output_formatters: dict[str, Stage] = {
        "json": JsonOutputFormatter(),
        "table": TableOutputFormatter(),
        "markdown": MarkdownOutputFormatter(),
    }
    
    # === MUTATION PIPELINE UNITS ===
    mutation_executors: dict[str, Stage] = {
        "delete": DeleteExecutor(),
        "move": MoveExecutor(),
        "rename": RenameExecutor(),
        "copy": CopyExecutor(),
        "restore": RestoreExecutor(),
    }
    
    # === EMBEDDING PIPELINE UNITS ===
    encoders: dict[str, Stage] = {
        "minilm": MiniLMEncoder(),
        "openai": OpenAIEmbedder(),
        "mock": MockEncoder(),
    }
    
    # === SEMANTIC DISCOVERY UNITS ===
    import_parsers: dict[str, Stage] = {
        "python": PythonImportParser(),
        "javascript": JSImportParser(),
        "multi": MultiLangImportParser(),
    }
    similarity_computers: dict[str, Stage] = {
        "cosine": CosineSimilarityComputer(),
        "euclidean": EuclideanSimilarityComputer(),
    }
    cluster_detectors: dict[str, Stage] = {
        "dependency": DependencyClusterDetector(),
        "graph": GraphClusterDetector(),
    }
    
    # === PERSISTENCE SYNC UNITS ===
    storage_adapters: dict[str, Stage] = {
        "disk": DiskWriteProcessor(),
        "graph": GraphWriteProcessor(),
        "relational": RelationalWriteProcessor(),
    }
    compactors: dict[str, Stage] = {
        "disk": DiskCompactor(),
        "none": NoCompactor(),
    }
    
    # === EXPORT PIPELINE UNITS ===
    serializers: dict[str, Stage] = {
        "json": JsonSerializer(),
        "graphml": GraphMLSerializer(),
        "csv": CsvSerializer(),
        "markdown": MarkdownSerializer(),
        "plantuml": PlantUMLSerializer(),
    }
    
    def get(self, category: str, name: str) -> Stage:
        """Get a processing unit by category and name."""
        ...
    
    def register(self, category: str, name: str, unit: Stage) -> None:
        """Register a custom processing unit."""
        ...
```

## Pipeline Composition

```python
class CompositePipeline(Pipeline):
    """
    Chains multiple pipelines together.
    The StageContext from one pipeline feeds into the next.
    """
    
    def __init__(self, pipelines: list[tuple[str, dict[str, Any]]]):
        """
        pipelines: list of (pipeline_name, kwargs) tuples
        """
        self.pipeline_sequence = pipelines
    
    def execute(self, config: PipelineConfig, **kwargs) -> StageContext:
        ctx = StageContext()
        
        for pipeline_name, pipeline_kwargs in self.pipeline_sequence:
            pipeline = PipelineRegistry().get_pipeline(pipeline_name)()
            ctx = pipeline.execute(config, **{**kwargs, **pipeline_kwargs})
            
            if ctx.status == PipelineStatus.FAILED:
                break
        
        return ctx

# Example: Full system initialization
init_pipeline = CompositePipeline([
    ("scan", {"traverse_processor": "bfs", "content_processor": "lazy"}),
    ("embedding", {"encoder": "minilm"}),
    ("semantic_discovery", {"import_parser": "multi"}),
    ("persistence_sync", {"storage_adapter": "disk"}),
])
```
