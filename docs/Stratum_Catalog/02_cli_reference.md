# CLI Reference

## Overview

Stratum CLI is a Click-based interface with 17 command groups and 63 leaf commands. Entry point: `cli/main.py` (1774 lines).

Global options:
```
--db TEXT              Kuzu database path (default: :memory:)
--vector-index TEXT    FAISS index file path
--checkpoint TEXT      Cache checkpoint directory (default: ./cache_checkpoint)
--verbose, -v          Increase verbosity (-v INFO, -vv DEBUG)
```

## Command Groups

### scan — Scan filesystem and create graph nodes

| Command | Description | Args | Key Options |
|---------|-------------|------|-------------|
| `scan path` | Scan a directory tree, create Path/Folder/File/Layer nodes | ENTRY_POINT | `--patterns`, `--mode recreate\|incremental`, `--no-embed`, `--cache`, `--dimension`, `--metric ip\|l2` |

```bash
stratum scan path ./my-project --patterns .py,.md --cache --mode incremental
```
```json
{
  "path_count": 142,
  "path_nodes_count": 420,
  "path_taxonomy_metrics": { "created": 300, "updated": 120 },
  "cache_classification": { "new": [...], "active": [...], "deleted": [...] },
  "path_content_ids_removed": 0
}
```

### ingest — Ingest content or taxonomy

| Command | Description | Args | Key Options |
|---------|-------------|------|-------------|
| `ingest content` | Ingest content files: load, parse, enrich, embed, store | SOURCE | `--items`, `--mode`, `--extensions`, `--cache`, `--loader disk\|directory`, `--no-router` |
| `ingest taxonomy` | Ingest taxonomy graph: TaxonomyNode + enum + edge tables | | `--source`, `--mode`, `--cache`, `--dimension` |

```bash
stratum ingest content ./docs --extensions '{"*":["MarkdownParser"]}' --cache
```
```json
{ "items_processed": 24, "artifacts_created": 89, "nodes_created": 89 }
```

```bash
stratum ingest taxonomy --source taxonomy.json --mode recreate
```
```json
{ "items_processed": 156, "nodes_created": 156, "nodes_updated": 0, "edges_created": 312, "enum_tables_created": 4, "vector_index_size": 156 }
```

### query — Query the graph

| Command | Description | Key Options |
|---------|-------------|-------------|
| `query combined` | Hybrid Cypher + semantic search | `--cypher`, `--semantic`, `--mode intersect\|union\|rank`, `--limit`, `--params` |
| `query semantic` | Natural language semantic search | TEXT, `--k`, `--table` |
| `query intersect` | Combined query — intersect mode | `--cypher`, `--semantic`, `--limit` |
| `query union` | Combined query — union mode | `--cypher`, `--semantic`, `--limit` |
| `query rank` | Combined query — rank mode (Cypher candidates, semantic ranking) | `--cypher`, `--semantic`, `--limit` |

```bash
stratum query combined --cypher "MATCH (f:File) RETURN f.name AS name" --semantic "configuration files" --mode rank --limit 10
```
```
node_id          | node_type | name             | path                    | semantic_score | cypher_match | semantic_match
-----------------+-----------+------------------+-------------------------+----------------+--------------+---------------
abc123...        | File      | config.json      | /project/config.json    | 0.95           | True         | True
def456...        | File      | settings.py      | /project/settings.py    | 0.87           | True         | True
```

### query bridge — Bi-directional taxonomy-content queries

| Command | Description | Args |
|---------|-------------|------|
| `query bridge content-for-taxonomy` | Find content nodes linked to a taxonomy node | TAXONOMY_NODE_ID |
| `query bridge taxonomy-for-content` | Find taxonomy nodes linked to a content node | CONTENT_ID CONTENT_TABLE |
| `query bridge full-path-context` | Return all info for a filesystem path | PATH_STR |
| `query bridge discover-tables` | Auto-discover content node tables | |

```bash
stratum query bridge content-for-taxonomy "550e8400-e29b-..."
```
```json
[{ "taxonomy_name": "...", "path": "/src/main.py", "content_id": 12345, "content_table": "PythonClass" }]
```

### context — Manage contexts

| Command | Description | Args/Key Options |
|---------|-------------|------------------|
| `context create` | Create a new context | NAME, `--description`, `--scope`, `--tags`, `--metadata` |
| `context get` | Get a context by ID or name | ID_OR_NAME |
| `context list` | List all contexts | `--scope` |
| `context update` | Update context properties | CONTEXT_ID, `--description`, `--tags`, `--name`, `--scope`, `--state` |
| `context delete` | Delete a context | CONTEXT_ID |
| `context add-participant` | Add a participant node to a context | CONTEXT_ID NODE_ID, `--type`, `--role` |
| `context remove-participant` | Remove a participant from a context | CONTEXT_ID NODE_ID, `--type` |
| `context participants` | List participants of a context | CONTEXT_ID, `--type` |
| `context add-relation` | Associate a relation ID with a context | CONTEXT_ID RELATION_ID |
| `context remove-relation` | Remove a relation from a context | CONTEXT_ID RELATION_ID |
| `context create-relation` | Create a relation and associate with context | CONTEXT_ID REL_TYPE SOURCE_ID TARGET_ID |

```bash
stratum context create my-context --description "Core modules" --scope domain --tags core,domain
```
```json
{ "id": "abcdef...", "name": "my-context", "description": "Core modules", "scope": "domain", "tags": ["core", "domain"], "metadata": {} }
```

### relation — Manage semantic relations

| Command | Description | Args/Key Options |
|---------|-------------|------------------|
| `relation add` | Create a semantic relation | REL_TYPE SOURCE_ID TARGET_ID, `--source-type`, `--target-type`, `--direction`, `--confidence`, `--context` |
| `relation remove` | Remove a semantic relation | REL_TYPE SOURCE_ID TARGET_ID |
| `relation register-type` | Register a custom relation type | NAME, `--from`, `--to` |
| `relation from-node` | List outbound relations from a node | NODE_ID |
| `relation to-node` | List inbound relations to a node | NODE_ID |
| `relation by-type` | List all relations of a type | REL_TYPE |
| `relation connected` | List all nodes connected to a node | NODE_ID |
| `relation find-path` | Find a semantic path between two nodes | SOURCE_ID TARGET_ID, `--max-depth`, `--type` |
| `relation reverse` | Reverse a relation (swap source/target) | REL_TYPE SOURCE_ID TARGET_ID |
| `relation subgraph` | Get relations scoped to a context | CONTEXT_ID |

```bash
stratum relation add "imports" "abc123" "def456" --confidence 0.95
```
```
imports:abc123:def456
```

```bash
stratum relation find-path "abc123" "xyz789" --max-depth 5
```
```
abc123 -> def456 -> ghi789 -> xyz789
```

### git — Git-Stratum bidirectional sync

| Command | Description | Key Options |
|---------|-------------|-------------|
| `git sync` | End-to-end: gitignore -> stage untracked -> commit | `--git-root`, `--auto-commit`, `--message` |
| `git gitignore` | Parse .gitignore and mark is_gitignored on nodes | `--git-root` |
| `git stage-untracked` | Find Stratum-tracked files not in git, git add | `--git-root` |
| `git commit` | Commit staged changes | `--auto-commit`, `--message` |
| `git status` | Show git status via Stratum bridge | `--git-root` |
| `git gate` | Check git commit gate — skip pipeline if HEAD unchanged | `--git-root`, `--mode auto\|off\|commit_gate\|diff\|full` |
| `git diff` | Compute git diff with rename detection | BASE TARGET, `--similarity`, `--include-untracked` |

```bash
stratum git sync --auto-commit --message "sync new files"
```
```json
{ "gitignore_count": 5, "gitignore_patterns": 12, "staged_count": 3, "staged_files": [...], "commit_ready": true, "commit_hash": "abc123..." }
```

### report — Generate distribution reports

| Command | Description | Key Options |
|---------|-------------|-------------|
| `report generate` | Generate one report | REPORT_NAME (8 choices), `--limit`, `--format text\|json\|csv` |
| `report all` | Run ALL 8 reports | `--format text\|json\|csv` |

Report choices: `layer-summary`, `extension-distribution`, `context-membership`, `depth-histogram`, `lifecycle-summary`, `layer-extension`, `folder-ranking`, `orphan-files`

```bash
stratum report generate extension-distribution --limit 5
```
```
# Extension Distribution
extension | count | total_size
----------+-------+-----------
.py       | 45    | 128000
.md       | 23    | 45000
.json     | 12    | 8900
.yaml     | 8     | 3200
.csv      | 5     | 1500
(5 rows)
```

### cache — Manage cache stores

| Command | Description | Args/Key Options |
|---------|-------------|------------------|
| `cache status` | Show cache manager statistics | |
| `cache invalidate` | Invalidate a cache entry | CATEGORY KEY |
| `cache clear` | Clear cache stores | CATEGORIES |
| `cache refresh` | Refresh cache from Kuzu graph | CATEGORIES |
| `cache flush-renames` | Flush cached rename changes to Kuzu | |
| `cache set-model` | Change embedding model | MODEL_NAME |
| `cache classify` | Classify paths against cache (new/active/deleted) | PATHS |
| `cache checkpoint save` | Save cache checkpoint to disk | `--path` |
| `cache checkpoint load` | Load cache checkpoint from disk | `--path` |

```bash
stratum cache status
```
```json
{ "initialized": false, "nodes": { "size": 420, "hit_count": 150, "miss_count": 30 }, "hashes": { "size": 100 }, ... }
```

### Other Commands

| Group/Command | Description | Args/Options |
|---------------|-------------|--------------|
| `stratum status` | Show overall system status | |
| `stratum cypher` | Execute arbitrary Cypher query | QUERY_STR, `--params` |
| `config show` | Show current configuration | |
| `stratum init` | Initialize a Stratum project | `--db`, `--vector-dimension`, `--vector-metric`, `--model-dir`, `--model-name`, `--checkpoint` |
| `embed single` | Embed a single text string | TEXT |
| `embed batch` | Batch-embed texts from file (one per line) | FILE |
| `index status` | Show vector index info | |
| `index save` | Save FAISS index to disk | PATH |
| `index load` | Load FAISS index from disk | PATH |
| `run history` | Show pipeline run history | PIPELINE_NAME, `--limit` |
| `stratum load` | Load content from disk files | SOURCE, `--pattern`, `--loader` |
| `taxonomy build` | Build/load a taxonomy graph from source | SOURCE_FILE, `--node-types` |
| `watch start` | Watch a directory tree and auto-sync | ENTRY_POINT, `--patterns`, `--debounce`, `--daemon` |
| `watch status` | Show if a watcher is active | |

```bash
stratum init --db ./stratum.db --vector-dimension 384
```
```
  Created Path table
  Created Folder table
  ...
Initialized Stratum project at ./stratum.db
Vector index: ./vector_index_384.faiss
```

```bash
stratum cypher "MATCH (f:File) RETURN f.name, f.extension LIMIT 3"
```
```json
[{ "f.name": "main.py", "f.extension": ".py" }, { "f.name": "config.json", "f.extension": ".json" }, ...]
```

```bash
stratum watch start ./src --daemon
```
```
Watching ./src... Ctrl+C to stop
```

## Complete Command Inventory

| Group | Commands |
|-------|----------|
| **scan** | `path` |
| **ingest** | `content`, `taxonomy` |
| **query** | `combined`, `semantic`, `intersect`, `union`, `rank` |
| **query bridge** | `content-for-taxonomy`, `taxonomy-for-content`, `full-path-context`, `discover-tables` |
| **context** | `create`, `get`, `list`, `update`, `delete`, `add-participant`, `remove-participant`, `participants`, `add-relation`, `remove-relation`, `create-relation` |
| **relation** | `add`, `remove`, `register-type`, `from-node`, `to-node`, `by-type`, `connected`, `find-path`, `subgraph`, `reverse` |
| **git** | `sync`, `gitignore`, `stage-untracked`, `commit`, `status`, `gate`, `diff` |
| **report** | `generate`, `all` |
| **cache** | `status`, `invalidate`, `clear`, `refresh`, `flush-renames`, `set-model`, `classify` |
| **cache checkpoint** | `save`, `load` |
| **embed** | `single`, `batch` |
| **index** | `status`, `save`, `load` |
| **run** | `history` |
| **watch** | `start`, `status` |
| **stratum** | `status`, `cypher`, `init`, `load` |
| **config** | `show` |
| **taxonomy** | `build` |
