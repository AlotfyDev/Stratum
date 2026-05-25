# Changelog

## P-22 (Current) — Integration & Polish

- 359 integration tests across S1-S25 scenarios
- `test_p22_integration.py` covers full pipeline end-to-end
- Cache checkpoint system with schema versioning
- GitCommitGate + GitDiffStage for rename detection and pipeline skipping
- Taxonomy incremental mode with lifecycle state diffing
- Context system with full CRUD + participant + relation management
- BiDirectionalQuery bridge for taxonomy↔content navigation
- Layer distribution reports (layer x extension cross)

## P-21 — Combined Query & Reports

- Hybrid Cypher + semantic query with 3 merge modes (intersect, union, rank)
- CombinedQuery interface in `adapters/queries/combined.py`
- DistributionReporter with 8 report types
- Report CLI commands (`report generate`, `report all`)
- Table-formatted CLI output via `_echo_table()`

## P-20 — Content Ingestion Pipeline

- Full IngestionPipeline with load → parse → enrich → embed → store → index
- ParserRouter with MarkdownStructuredParser, PythonParser, PlantUmlParser, DoclingPDFParser, RawGenericParser
- EnrichmentStage that prepends context/relation/layer/sibling metadata
- GraphStorageStage for dynamic content tables
- VectorIndexStage for FAISS indexing

## P-19 — Caching & Filtering

- CacheManager with 6 stores (Node, Hash, Embedding, Metadata, Query, RunState)
- CacheFilterStage for path classification (new/active/changed/deleted)
- CachedEmbeddingAdapter wrapping ONNX embedder with LRU cache
- Checkpoint save/load with schema versioning
- RunStateStore for pipeline history

## P-18 — Git Integration

- GitignoreStage (parse .gitignore via pathspec, mark is_gitignored)
- GitStageUntrackedStage (git add untracked Stratum-tracked files)
- GitCommitStage with auto-commit support
- GitCommitGate (skip pipeline if HEAD unchanged)
- GitDiffStage with rename detection and cache cascade

## P-17 — Watch Daemon

- FileSystemWatcherStage and FileSystemWatcherDaemon
- watchdog.Observer integration with debounced event handling
- One-shot and continuous daemon modes
- CLI: `watch start`, `watch status`

## P-16 — Taxonomy Enhancements

- TaxonomyIngestionPipeline with schema creation
- TaxonomyDiffStage for lifecycle computation
- TaxonomyGraphStorageStage: schema + enums + nodes + classification + edges
- Enum tables (NodeType, DomainType, RelationType, Status)
- 18 relation types for taxonomy edges

## P-15 — Path Pipeline

- PathScanStage with recursive os.scandir
- PathToTaxonomyStage creating Path/Folder/File/Layer/TaxonomyNode
- Hierarchy edges (FOLDER_CONTAINS_FOLDER, FOLDER_CONTAINS_FILE)
- Sibling edges (FOLDER_SIBLING_OF, FILE_SIBLING_OF)
- Layer auto-population (1 per depth level)

## P-14 — MCP Server

- FastMCP server with 31 tools across 7 categories
- JSON envelope `{success, data}` / `{success, error}` response format
- All functionality exposed: scan, ingest, query, context, relations, reports, git

## P-13 — Adapter Layer

- Abstract interfaces: EmbeddingAdapter, GraphDBAdapter, VectorIndexAdapter
- KuzuGraphAdapter with Cypher execution, transactions, node/rel CRUD
- ONNXEmbeddingAdapter with multilingual-e5-small + mean-pool normalization
- FaissVectorIndexAdapter with IDMap + IP/L2 support
- AdapterFactory for creation

## P-12 — Pipeline Foundation

- Pipeline, Stage, ProcessingUnit ABCs
- Error recovery with retry/skip/abort actions
- Loader ABC with DiskFileLoader and DirectoryLoader

## P-11 — Initial CLI

- Click-based CLI with global options (`--db`, `--vector-index`, `--checkpoint`, `--verbose`)
- Initial command groups: scan, ingest, query, embed, index
- `stratum init` for project initialization
- `stratum status` for system overview
- `stratum cypher` for arbitrary Cypher execution

## P-10 — Taxonomy Core

- TaxonomyGraph, TaxonomyNode, TaxonomyEdge dataclasses
- NodeType, DomainType, RelationType, Status, RelationDirection enums
- SubGraph with bridge edges to parent graph
- Impact analysis (walk dependents + composites)
- Validation and coverage reporting

## P-09 — Concept / Foundations

- Project structure established
- Kuzu v0.11.3 integration
- FAISS integration
- ONNX Runtime integration
- README and setup.py
