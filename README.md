# Stratum

Layered graph pipeline engine that transforms filesystem trees into property graphs with vector embeddings.

## Architecture

3 pipeline modes — **Path**, **Content**, **Taxonomy** — feeding into an embedded Kuzu graph database with ONNX-powered vector embeddings and FAISS similarity search.

```
                 +-----------+
                 |  CLI /    |
                 |  MCP      |
                 +-----+-----+
                       |
              +--------v--------+
              |  AdapterFactory  |
              +--------+--------+
                       |
         +-------------+-------------+
         |             |             |
   +-----v----+  +----v----+  +-----v------+
   | Kuzu DB  |  | ONNX    |  | FAISS      |
   | Adapter  |  | Embed   |  | Vector     |
   +-----+----+  +----+----+  +-----+------+
         |            |              |
   +-----v------------v--------------v------+
   |           Pipeline Engine               |
   |  PathPipeline | IngestionPipeline       |
   |  TaxonomyIngestionPipeline              |
   +----------------------------------------+
```

## Dependencies

### Required (pip-installable)

| Package | Version | Purpose |
|---------|---------|---------|
| `kuzu` | >=0.11.0 | Embedded graph database |
| `faiss-cpu` | >=1.7.0 | Vector similarity index |
| `numpy` | >=1.24.0 | Numerical arrays |
| `onnxruntime` | >=1.15.0 | ONNX model inference |
| `transformers` | >=4.30.0 | HuggingFace tokenizer |
| `sentencepiece` | >=0.1.99 | Tokenizer subword model |
| `click` | >=8.0 | CLI framework |
| `GitPython` | >=3.1.0 | Git integration |
| `pathspec` | >=0.11.0 | .gitignore parsing |
| `watchdog` | >=3.0.0 | File system watcher |
| `mcp` | >=1.0.0 | MCP server |

### External Model (download separately)

**multilingual-e5-small** ONNX model (not bundled):

1. Download from HuggingFace: `onnx/export ONNXModelName/multilingual-e5-small`
2. Place model files (`.onnx`, tokenizer configs etc.) in a local directory
3. Point Stratum at it via `AdapterFactory.create_embedding(model_dir=...)`

## Quick Start

```bash
# Install
pip install -e .

# Initialize a project
stratum init --db ./stratum.db --vector-dimension 384

# Scan a directory
stratum scan path ./my-project --patterns .py,.md --mode incremental

# Query
stratum query semantic "configuration files" --k 5

# Reports
stratum report all
```

## CLI

17 command groups, 63 leaf commands — see `docs/Stratum_Catalog/02_cli_reference.md`.

## MCP

31 tools exposed as a FastMCP server — see `docs/Stratum_Catalog/03_mcp_reference.md`.

## Data Model

6 node types (Path, Folder, File, Layer, Context, TaxonomyNode) + 16+ relationship tables — see `docs/Stratum_Catalog/04_data_model.md`.
