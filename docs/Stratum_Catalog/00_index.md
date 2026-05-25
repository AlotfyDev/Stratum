# Stratum Catalog — Index

**File System Layered Graph Engine**

A structured reference for CLI users, MCP consumers, and integrators working with Stratum — a filesystem-to-knowledge-graph pipeline that scans directories, builds layered graph representations in Kuzu (embedded property graph DB), generates vector embeddings via ONNX, indexes them in FAISS, and provides hybrid Cypher+semantic query capabilities.

## Catalog Sections

| # | File | Description |
|---|------|-------------|
| 01 | [Architecture Overview](01_architecture_overview.md) | System architecture, component relationships, data flow diagrams, pipeline stage ordering |
| 02 | [CLI Reference](02_cli_reference.md) | All 17 command groups, 63 leaf commands — arguments, options, examples |
| 03 | [MCP Reference](03_mcp_reference.md) | All 31 MCP tools — categories, parameters, return types, examples |
| 04 | [Data Model](04_data_model.md) | Kuzu schema: 6 node tables, 16+ relationship tables, lifecycle states, ER diagram |
| 05 | [Adapter Catalog](05_adapter_catalog.md) | Interfaces, implementations, pipelines, stages, parsers |
| 06 | [Query Catalog](06_query_catalog.md) | CombinedQuery, BiDirectionalQuery, registries, reports |
| 07 | [Cache Model](07_cache_model.md) | CacheManager, 6 stores, CacheFilterStage, checkpoints, git integration |
| 08 | [Glossary](08_glossary.md) | Acronyms and terms |
| 09 | [Changelog](09_changelog.md) | Version history from P-01 through current |

## Quick Links

- **CLI entry point**: `cli/main.py` — Click-based, 1774 lines
- **MCP server**: `cli/mcp_server.py` — FastMCP, 788 lines, 31 tools
- **Graph adapter**: `adapters/graph.py` (KuzuGraphAdapter)
- **Embedding adapter**: `adapters/embedding.py` (ONNXEmbeddingAdapter)
- **Vector index**: `adapters/vector_index.py` (FaissVectorIndexAdapter)
- **Pipeline framework**: `adapters/pipeline.py` (Pipeline, Stage, ProcessingUnit)
- **Integration tests**: `test_p22_integration.py` — 359 tests, S1-S25

## Key Stats

| Metric | Value |
|--------|-------|
| CLI command groups | 17 |
| CLI leaf commands | 63 |
| MCP tools | 31 |
| Node tables (Kuzu) | 6 |
| Relationship tables | 16+ |
| Pipeline implementations | 4 |
| Stage implementations | 18 |
| Cache stores | 6 |
| Report types | 8 |
| Parser types | 6 |
