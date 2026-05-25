# Module Structure

```
src/
├── models/
│   ├── enums.py              # NodeState, OSPlatform, SemanticRelationType, ContextScope, RelationDirection, ContentEncoding, FileType, EmbeddingModel, SimilarityMetric, CacheInvalidationPolicy, ExportFormat
│   ├── mixins.py             # VersionedMixin
│   ├── semantic_relations.py # SemanticRelation, NodeSemanticRegistry, SemanticRelationRegistry
│   ├── context.py            # Context, ContextRegistry
│   ├── content.py            # Content
│   ├── embeddings.py         # Embedding, EmbeddingRegistry
│   ├── layer.py              # Layer
│   ├── nodes.py              # FileSystemNode, ContentNode, FolderNode
│   ├── starting_point.py     # StartingPointNode
│   └── registry.py           # FileSystemRegistry
├── persistence/
│   ├── base.py               # PersistenceAdapter (ABC)
│   ├── disk_file.py          # DiskFileAdapter (First Version)
│   ├── graph_db.py           # GraphDBAdapter (uses Cypher under the hood)
│   ├── relational_db.py      # RelationalDBAdapter
│   └── nosql.py              # NoSQLAdapter
├── cache/
│   ├── base.py               # CacheAdapter (ABC)
│   ├── memory.py             # InMemoryLRUCache (First Version)
│   ├── graph_cache.py        # GraphCacheAdapter
│   ├── tiered.py             # TieredCache
│   └── embedding_cache.py    # EmbeddingCacheAdapter
├── presentation/
│   ├── cli.py                # CLIPresenter (thin wrapper)
│   ├── formatters.py         # Output formatters (table, json, markdown)
│   └── error_handler.py      # Business error → user message mapping
├── artifacts/
│   ├── registry.py           # ArtifactRegistry
│   ├── exporters.py          # Export engines (JSON, GraphML, CSV, Markdown)
│   └── schemas.py            # Export schema models
├── scanner.py                # FileSystemScanner
├── path_utils.py             # Cross-platform path utilities
├── insights.py               # Analytics engine
└── encoder.py                # Embedding encoder wrapper
```
