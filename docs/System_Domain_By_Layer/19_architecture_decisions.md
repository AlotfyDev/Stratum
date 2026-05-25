# Architecture Decisions

## 15.1 Adapter Pattern for Persistence
- Zero coupling to any database provider
- Easy to swap providers without changing domain logic
- Each adapter handles its own serialization/deserialization
- Registry → adapter → provider (clean separation)

## 15.2 Adapter Pattern for Cache
- Embedding encode/decode operations are expensive → caching is critical
- Cache keyed by `content_hash` not `file_path` (content can move, hash stays same)
- TTL = 0 for embeddings (don't expire, only invalidate on content change)
- Tiered cache recommended for production: RAM (hot) → Disk (warm) → DB (cold)

## 15.3 Content vs Context Separation
- **Content** = file data (bytes, text, encoding, hash)
- **Context** = semantic grouping (participants, relations, scope)
- Completely different concerns, different lifecycles, different caches

## 15.4 Embedding Strategy
- Generate embeddings only for text/code files (skip binary)
- Cache embeddings by content hash
- Batch encode during scan (not on-demand)
- Use `all-MiniLM-L6-v2` (384 dims) for offline, `text-embedding-3-small` (1536) for API-based

## 15.5 Cypher & Graph Query Languages
- **Cypher** is Neo4j's query language, not a standalone component
- It lives inside `GraphDBAdapter` as an implementation detail
- Our architecture is query-language-agnostic via `PersistenceAdapter` ABC
- Same applies to Gremlin (Amazon Neptune), GQL (upcoming standard)

## 15.6 Graph Cache
- Caches expensive graph traversal results (shortest paths, connected components, centrality)
- Invalidated when semantic relations change (tracked via `SemanticRelationRegistry.version`)
- Separate from node/embedding caches (different invalidation triggers)
- TTL = 0 (only invalidate on relation mutations, not time-based)

## 15.7 First Version Stack
- **Persistence**: `DiskFileAdapter` (JSON for nodes, deferred format decision for embeddings)
- **Cache**: `InMemoryLRUCache` + `GraphCacheAdapter` + `EmbeddingCacheAdapter`
- **Embeddings**: `all-MiniLM-L6-v2` (offline, no API dependency)
- **No external DB required** - works out of the box with disk files

## 15.8 Tech Stack Discussion
- Technology choices (file formats, embedding models, DB drivers) deferred until architecture is stable
- Architecture decisions documented here are provider-agnostic
- Adapter pattern ensures we can swap providers without refactoring domain logic

## 15.9 Presentation Layer Isolation
- CLI is a **thin wrapper** - zero business logic
- All operations delegated to `FileSystemRegistry` and use cases
- Input/Output contracts via Pydantic models (validation + formatting only)
- Error mapping layer translates business errors to user-friendly messages
- Enables future API/GUI layers without refactoring

## 15.10 Artifact Schemas
- Artifacts are **read-only snapshots** - never modify main registry
- Multiple export formats (JSON, GraphML, CSV, Markdown, PlantUML)
- Schemas designed for interoperability (Gephi, Neo4j import, visualization tools)
- Versioned export format for backward compatibility
