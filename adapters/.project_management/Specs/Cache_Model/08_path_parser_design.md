# PathParser — Design Spec

## 1. Why PathParser is different

The PathParser is architecturally distinct from every existing parser in the system:

| Aspect | Content Parsers | PathParser |
|--------|----------------|------------|
| Input | `(content: str, source_path: str)` | `(root_dir: str, ...)` |
| Output | `list[ParsedArtifact]` (line-addressable) | `list[PathArtifact]` (path-tree entries) |
| What it parses | File contents | Directory tree structure |
| `line_span` | Maps to lines in file | **Not applicable** |
| Cardinality | 1 file → N artifacts | 1 scan → M artifacts (whole tree) |
| Pipeline role | Downstream (content analysis) | **Entry point** — every other node depends on path nodes |

**The PathParser is the ENTRY POINT to the entire pipeline.** No content can be parsed, no embeddings computed, no relationships discovered until path nodes exist. It produces the foundational `AbsolutePath`, `RelativePath`, `FolderNode`, and `ContentNode` that every other taxonomy node relates to via `ASSOCIATED_WITH`.

## 2. watchfiles integration

### watchfiles capability assessment (v1.1.0)

watchfiles provides:

| Feature | API | Rust-backed? | Used for? |
|---------|-----|-------------|-----------|
| File change watching | `watch()` sync generator | Yes | Detect ADDED/MODIFIED/DELETED after initial scan |
| Async file watching | `awatch()` async generator | Yes | Same, but async pipeline |
| Path filtering | `BaseFilter`, `DefaultFilter`, `PythonFilter` | No (Python) | Ignore patterns for both watch and scan |
| Change enum | `Change.added`, `.modified`, `.deleted` | Yes | Lifecycle state mapping |
| Watch-on-change restart | `run_process()` | Yes | Not used for PathParser |

watchfiles does **NOT** provide:
- One-shot filesystem scanning/listing (no `list_files()` / `walk()` API)
- File metadata (size, timestamps, permissions)
- Content reading or hashing

The Rust backend (`_rust_notify.RustNotify`) is a watcher-only wrapper around the `notify` crate. There is no walker/scanner exposed to Python.

### Hybrid scanning approach

Since watchfiles lacks a one-shot scan API, the PathParser uses a **hybrid strategy**:

```
┌─────────────────────────────────────────────────────┐
│                   PathParser                         │
│                                                      │
│  ┌─────────────────────┐   ┌──────────────────────┐  │
│  │  INITIAL SCAN        │   │  INCREMENTAL WATCH    │  │
│  │  (os.scandir)        │   │  (watchfiles.awatch)  │  │
│  │                      │   │                       │  │
│  │  - C-optimized walk  │   │  - Rust notify backend│  │
│  │  - Full tree listing │   │  - Change events only │  │
│  │  - stat() each entry │   │  - No stat overhead   │  │
│  │  - Produces complete │   │  - Produces delta     │  │
│  │    PathArtifact list │   │    PathArtifact list  │  │
│  └──────────┬──────────┘   └───────────┬──────────┘  │
│             │                          │              │
│             └──────────┬───────────────┘              │
│                        ▼                              │
│              List[PathArtifact]                       │
└─────────────────────────────────────────────────────┘
```

**Initial scan** uses `os.scandir()` recursively — it's implemented in C and is 2-10× faster than `os.walk()` or `pathlib.rglob()` for large trees. It collects full metadata (`stat` results) for every entry.

**Incremental watching** uses `watchfiles.awatch()` as an async generator. After the initial scan produces the baseline, the watcher produces only deltas (added/modified/deleted paths), which are much cheaper.

### Change → LifecycleState mapping

| watchfiles.Change | Lifecycle state | Node action |
|------------------|-----------------|-------------|
| `Change.added` | `CREATED` | Create new AbsolutePath + ContentNode/FolderNode |
| `Change.modified` | `UPDATED` | Update content hash, re-parse content, re-embed |
| `Change.deleted` | `DELETED` | Mark path as tombstoned, cascade invalidation |

## 3. PathArtifact design (Option B + Option C — recommended hybrid)

### Decision: Separate PathArtifact + Scanner ABC

**Option B (PathArtifact dataclass)** is the recommended artifact type — clean semantics, no dummy fields.

**Option C (Scanner ABC)** is the recommended new abstraction — parallel hierarchy to Parser ABC for the fundamentally different scanning operation.

**Option A (extend ParsedArtifact) is rejected** because:
- `line_span=(0,0)` creates ambiguity in `ParsedContentCollector` which sorts and detects overlap by `line_span`
- `content=""` is wasteful and confusing
- It conflates two fundamentally different concerns (content parsing vs filesystem scanning)
- The `ParserRouter` and `ParsedContentCollector` pipelines would need special-case guards

### PathArtifact dataclass

```python
@dataclass
class PathArtifact:
    """Result of a filesystem scan — one per directory entry.

    Unlike ParsedArtifact (which is line-addressable content),
    PathArtifact represents a single node in the filesystem tree
    with full metadata from stat().
    """
    parser_name: str = "PathParser"
    path_string: str                           # Absolute, OS-native path
    path_hash: str                             # SHA256 of normalized path_string
    artifact_type: str                         # "folder_node" | "content_node" | "absolute_path"
    depth: int                                 # Path depth from root (0 = root dir)
    extension: str = ""                        # File extension (empty for folders)
    file_size: int = 0                         # Bytes (0 for folders)
    modified_time: float = 0.0                 # os.stat().st_mtime
    created_time: float = 0.0                  # os.stat().st_ctime
    parent_path: str | None = None             # Absolute path of parent directory
    is_dir: bool = False
    is_symlink: bool = False
    permissions: int = 0                       # stat().st_mode
    metadata: dict = field(default_factory=dict)
```

### Scanner ABC (parallel hierarchy to Parser ABC)

```python
class Scanner(ABC):
    """Abstract scanner — parallel hierarchy to Parser.

    Where Parser parses file content (str → list[ParsedArtifact]),
    Scanner walks the filesystem (dir → list[PathArtifact]).

    Two modes:
    1. scan_sync — one-shot full directory walk
    2. watch_async — async generator for incremental change events
    """

    @abstractmethod
    def scan_sync(self, root_dir: str, /) -> list[PathArtifact]:
        """Full synchronous filesystem scan.
        
        Returns the complete path tree as a flat list of PathArtifacts.
        """
        ...

    @abstractmethod
    async def watch_async(
        self, root_dir: str, /,
    ) -> AsyncGenerator[list[PathArtifact], None]:
        """Incremental file change watcher.

        Yields batches of PathArtifacts representing filesystem changes
        since the last yield. The first yield may be empty (baseline)
        or may be a full re-scan if the watcher missed events.

        Maps watchfiles.Change → artifact_type metadata.
        """
        yield []
```

### Why hybrid Option B + C

| Concern | Option B handles | Option C handles |
|---------|-----------------|-----------------|
| Clean data model | ✅ PathArtifact is clean | — |
| No dummy fields | ✅ No line_span/content | — |
| Separate abstraction | — | ✅ Scanner ABC is distinct from Parser |
| Integration with Router | Use adapter/converter | ScannerRouter (analogous to ParserRouter) |
| Pipeline integration | PathArtifact payload field | PathScannerStage (separate from ParseStage) |

The two options are complementary, not competing. PathArtifact is the **data**, Scanner is the **interface**.

## 4. Scanner implementation

### 4.1 FileSystemScanner (concrete Scanner)

```python
class FileSystemScanner(Scanner):
    """Concrete scanner using os.scandir + optional watchfiles watching.

    Initial scan: os.scandir recursive walk (C-optimized, stat per entry).
    Incremental: watchfiles.awatch async generator.

    Configuration:
    - follow_symlinks: bool = False
    - include_hidden: bool = True
    - watch_filter: BaseFilter | None = DefaultFilter()
    - respect_gitignore: bool = False (future)
    """

    def __init__(
        self,
        follow_symlinks: bool = False,
        include_hidden: bool = True,
        watch_filter: BaseFilter | None = None,
        ignore_permission_denied: bool = True,
    ) -> None:
        self._follow_symlinks = follow_symlinks
        self._include_hidden = include_hidden
        self._watch_filter = watch_filter or DefaultFilter()
        self._ignore_permission_denied = ignore_permission_denied
```

### 4.2 Initial scan algorithm

```python
def scan_sync(self, root_dir: str, /) -> list[PathArtifact]:
    """Full synchronous scan using os.scandir.

    Complexity: O(n) where n = number of filesystem entries
    Memory: O(n) for the flat artifact list
    
    Uses iterative stack (not recursion) to avoid
    recursion depth issues on deep trees.
    """
    root = Path(root_dir).resolve()
    artifacts: list[PathArtifact] = []
    # BFS-style: push (dir_to_scan, parent_artifact) onto stack
    stack: list[tuple[Path, PathArtifact | None]] = [(root, None)]

    while stack:
        current_path, parent_artifact = stack.pop()
        try:
            with os.scandir(current_path) as it:
                entries = list(it)
        except PermissionError:
            if self._ignore_permission_denied:
                continue
            raise

        # Sort: folders first (for ordered tree), then alphabetically
        entries.sort(key=lambda e: (not e.is_dir(follow_symlinks=False), e.name))

        for entry in entries:
            if not self._include_hidden and entry.name.startswith("."):
                continue
            if not self._follow_symlinks and entry.is_symlink():
                continue
            if not self._watch_filter(Change.added, entry.path):
                continue

            artifact = self._entry_to_artifact(entry, parent_artifact)
            artifacts.append(artifact)

            if entry.is_dir(follow_symlinks=False):
                stack.append((Path(entry.path), artifact))

    return artifacts
```

### 4.3 Incremental watch algorithm

```python
async def watch_async(
    self, root_dir: str, /,
) -> AsyncGenerator[list[PathArtifact], None]:
    """Async generator yielding file change batches.
    
    Uses watchfiles.awatch with the configured filter.
    Each yield produces PathArtifacts for changed files only.
    
    The 'change' is encoded in PathArtifact.metadata["filesystem_change"]:
    - "added" → CREATED lifecycle
    - "modified" → UPDATED lifecycle
    - "deleted" → DELETED lifecycle
    
    For deleted files, only path_string and path_hash are populated
    (stat metadata is stale/nonexistent).
    """
    async for changes in awatch(
        root_dir,
        watch_filter=self._watch_filter,
        recursive=True,
        ignore_permission_denied=self._ignore_permission_denied,
    ):
        batch: list[PathArtifact] = []
        for change, path_str in changes:
            path = Path(path_str)
            if change == Change.deleted:
                # Deleted: only path info, no stat available
                artifact = self._deleted_artifact(path_str)
            else:
                # Added or modified: full stat
                try:
                    stat_result = path.stat(follow_symlinks=False)
                    ext = path.suffix.lower()
                    depth = len(path.resolve().relative_to(
                        Path(root_dir).resolve()
                    ).parts)
                    parent = str(path.parent) if path.parent != path else None
                    artifact = PathArtifact(
                        path_string=str(path.resolve()),
                        path_hash=self._hash_path(str(path.resolve())),
                        artifact_type="folder_node" if path.is_dir() else "content_node",
                        depth=depth,
                        extension=ext,
                        file_size=stat_result.st_size if not path.is_dir() else 0,
                        modified_time=stat_result.st_mtime,
                        created_time=stat_result.st_ctime,
                        parent_path=parent,
                        is_dir=path.is_dir(),
                        is_symlink=path.is_symlink(),
                        permissions=stat_result.st_mode,
                        metadata={"filesystem_change": change.name},
                    )
                except (OSError, PermissionError):
                    continue
            batch.append(artifact)
        yield batch
```

### 4.4 Performance characteristics

| Scenario | Initial scan (100K files) | Incremental (10 changes) |
|----------|------------------------|--------------------------|
| `os.scandir` based | ~2-5s (C-level iterator) | N/A |
| watchfiles `awatch` | N/A | ~5-20ms (Rust notify) |
| Python `os.walk` | ~10-30s (baseline) | N/A |
| Python `pathlib.rglob` | ~15-40s (slowest) | N/A |

watchfiles adds value primarily in the **incremental** case. For initial scan, `os.scandir` is already optimal.

### 4.5 One-shot mode (no watching)

```python
class FileSystemScanner(Scanner):
    def __init__(self, use_watchfiles: bool = True) -> None:
        self._use_watchfiles = use_watchfiles
        ...

    async def watch_async(self, root_dir: str, /) -> AsyncGenerator[...]:
        if not self._use_watchfiles:
            yield []  # No-op: one-shot mode
            return
        async for batch in self._awatch_impl(root_dir):
            yield batch
```

## 5. Path types produced

| `artifact_type` | Fields | Description | Maps to taxonomy node |
|----------------|--------|-------------|----------------------|
| `folder_node` | path_string, depth, parent_path, is_dir=True | Directory entry | `FolderNode(FileSystemNode)` → `ASSOCIATED_WITH` → `AbsolutePath` |
| `content_node` | path_string, depth, extension, file_size, mtime, parent_path, is_dir=False | File with full stat metadata | `ContentNode(FileSystemNode)` → `ASSOCIATED_WITH` → `AbsolutePath` |
| `absolute_path` | path_string, path_hash, depth | Pure path reference (no content) | `AbsolutePath(NodeType.PATH)` |
| `relative_path` | path_string, context_name, starting_point | Computed relative to a starting point | `RelativePath(NodeType.PATH)` — created downstream from FolderNode/ContentNode |

**Note:** `folder_node` and `content_node` artifacts each imply an `absolute_path` counterpart. The PathParser produces `folder_node` and `content_node` artifacts directly; `AbsolutePath` nodes are created from these during the taxonomy node creation stage. `RelativePath` nodes are derived later during context resolution.

### Example output

For tree:
```
/home/user/project/
├── src/
│   ├── main.py
│   └── utils.py
└── README.md
```

| artifact_type | path_string | depth | parent_path | extension | file_size |
|-------------|-------------|-------|-------------|-----------|-----------|
| `folder_node` | `/home/user/project` | 0 | None | "" | 0 |
| `folder_node` | `/home/user/project/src` | 1 | `/home/user/project` | "" | 0 |
| `content_node` | `/home/user/project/src/main.py` | 2 | `/home/user/project/src` | `.py` | 1024 |
| `content_node` | `/home/user/project/src/utils.py` | 2 | `/home/user/project/src` | `.py` | 512 |
| `content_node` | `/home/user/project/README.md` | 1 | `/home/user/project` | `.md` | 256 |

7 path nodes total (2 folder, 3 content) → 7 AbsolutePath nodes + 2 FolderNode + 3 ContentNode in taxonomy.

## 6. Integration with existing pipeline

### 6.1 Stage order

```
[Pipeline Start]
  │
  ├─ [1. PathScanStage]          ← NEW: replaces DiskFileLoader / DirectoryLoader
  │   ├─ FileSystemScanner.scan_sync() → list[PathArtifact]
  │   ├─ Filters against NodeCacheStore.by_path (only new/modified pass)
  │   └─ Writes PathArtifacts to payload["path_artifacts"]
  │
  ├─ [2. TaxonomyNodeCreationStage]  ← NEW: creates graph nodes from PathArtifacts
  │   ├─ For each PathArtifact:
  │   │   ├─ Create AbsolutePath taxonomy node
  │   │   ├─ Create FolderNode or ContentNode taxonomy node
  │   │   └─ Wire ASSOCIATED_WITH relationship
  │   └─ Remembers created node IDs
  │
  ├─ [3. LoadParseStage]          ← MODIFIED: uses PathArtifact paths, not raw load
  │   ├─ Reads file content for each content_node artifact
  │   ├─ Routes content to ParserRouter
  │   └─ Produces ParsedArtifacts as before
  │
  ├─ [4. EmbedStage]
  ├─ [5. GraphStorageStage]
  └─ [6. VectorIndexStage]
```

### 6.2 PathScanStage

```python
class PathScanStage(Stage):
    """First stage: scan filesystem and produce PathArtifacts."""

    def __init__(
        self,
        scanner: Scanner,
        cache_store: NodeCacheStore | None = None,
    ) -> None:
        super().__init__("path_scan", [_PathScanUnit(scanner, cache_store)])
```

```python
class _PathScanUnit(ProcessingUnit):
    def __init__(self, scanner: Scanner, cache_store: NodeCacheStore | None) -> None:
        self._scanner = scanner
        self._cache = cache_store

    def process(self, payload: dict, /) -> dict:
        root_dir = payload["source"]
        raw_artifacts = self._scanner.scan_sync(root_dir)

        if self._cache is not None:
            artifacts = [
                a for a in raw_artifacts
                if self._is_new_or_modified(a, self._cache)
            ]
        else:
            artifacts = raw_artifacts

        payload["path_artifacts"] = artifacts
        payload["_scan_meta"] = {
            "total_found": len(raw_artifacts),
            "new_or_modified": len(artifacts),
            "root_dir": root_dir,
        }
        return payload

    @staticmethod
    def _is_new_or_modified(artifact: PathArtifact, cache: NodeCacheStore) -> bool:
        cached = cache.get_node_by_path(artifact.path_string)
        if cached is None:
            return True  # New path
        if cached.lifecycle_state == "deleted":
            return True  # Resurrected
        # Compare mtime and size for content_node
        if not artifact.is_dir:
            cached_mtime = cached.metadata.get("modified_time", 0)
            if artifact.modified_time > cached_mtime:
                return True
            cached_size = cached.metadata.get("file_size", -1)
            if artifact.file_size != cached_size:
                return True
        return False
```

### 6.3 Relationship to existing load.py

The current `DiskFileLoader` / `DirectoryLoader` in `adapters/stages/load.py` is replaced by the combination of `PathScanStage` + `LoadParseStage`:

| Old (`load.py`) | New |
|-----------------|-----|
| `DiskFileLoader.load()` — walks filesystem, reads content, returns dicts | `PathScanStage` — walks filesystem, returns PathArtifacts (no content) |
| `DirectoryLoader.load()` — similar | `LoadParseStage` — reads content FROM PathArtifact paths, routes to parsers |
| Truncates content to 1000 chars | Reads full content (separate concern) |
| Hard-coded extension filter `{.md, .txt, .py, .json}` | Extension filtering moved to Scanner config AND/OR parser routing |

The separation of concerns is:
- **PathScanStage**: "What exists on disk?" (path tree + metadata)
- **LoadParseStage**: "What's in each file?" (content → parsed artifacts)

### 6.4 PathRouter (analogous to ParserRouter)

```python
class PathRouter:
    """Routes PathArtifacts to pipeline stages based on artifact_type."""

    def route(
        self, artifacts: list[PathArtifact], /
    ) -> dict[str, list[PathArtifact]]:
        """Group artifacts by type for targeted processing."""
        grouped: dict[str, list[PathArtifact]] = {
            "folder_node": [],
            "content_node": [],
        }
        for a in artifacts:
            grouped.setdefault(a.artifact_type, []).append(a)
        return grouped
```

## 7. File manifest

```
adapters/parsers/
├── __init__.py                    ← ADD: PathArtifact, Scanner, PathParserABC
├── path/                          ← NEW module
│   ├── __init__.py                ← Module exports
│   ├── artifacts.py               ← PathArtifact dataclass
│   ├── scanner.py                 ← FileSystemScanner(Scanner) implementation
│   ├── parser.py                  ← PathParserABC concrete (delegates to scanner)
│   └── router.py                  ← PathRouter
├── ... (existing parsers — unchanged)
└── router.py                      ← ADD: PathRouter import/export, optional ScannerRouter
```

### File contents summary

| File | Contents |
|------|----------|
| `adapters/parsers/path/__init__.py` | `from .artifacts import PathArtifact; from .scanner import FileSystemScanner; from .parser import PathParser; from .router import PathRouter` |
| `adapters/parsers/path/artifacts.py` | `@dataclass PathArtifact` definition with all fields |
| `adapters/parsers/path/scanner.py` | `Scanner(ABC)` base class + `FileSystemScanner` concrete implementation with `scan_sync()` and `watch_async()` |
| `adapters/parsers/path/parser.py` | `PathParserABC(ABC)` extending `Scanner` mixin + `PathParser` concrete (bridges Scanner to ParsedArtifact if needed for interop) |
| `adapters/parsers/path/router.py` | `PathRouter` with `route()` grouping method |
| `adapters/parsers/__init__.py` | Add `PathArtifact`, `Scanner`, `PathParserABC` to exports and `__all__` |

## 8. Edge cases

### 8.1 Symlinks
- **Default: skip** (`follow_symlinks=False`)
- Symlinks to directories: would create duplicate folder trees → infinite loops
- Symlinks to files: content may be identical → hash collisions
- If followed: track resolved path (`os.path.realpath`) separately in metadata

### 8.2 Binary files
- Scanned as `content_node` with extension metadata (e.g., `.png`, `.bin`)
- Content parsing is **skipped** by ParserRouter (no parser registered for binary extensions)
- The path node still exists → it's indexable, searchable by path, but no content analysis

### 8.3 Hidden files/directories
- **Default: include** all files (`include_hidden=True`)
- Filtering deferred to pipeline level (Scanner → Stage → config)
- `DefaultFilter` already ignores `__pycache__`, `.git`, `.hg`, `.svn`, `node_modules`, etc.
- Users can customize via `Scanner(watch_filter=CustomFilter())`

### 8.4 Permission errors
- `PermissionError` caught per-directory during `os.scandir()` iteration
- Non-fatal: skip the directory, continue the scan, log warning
- Configurable via `ignore_permission_denied=True` (default)

### 8.5 Very large directories (100K+ files)
- `os.scandir()` is C-level and memory-efficient (iterator-based)
- The flat `list[PathArtifact]` has ~500 bytes per entry → ~50MB for 100K files
- **Memory optimization**: paginated/batched processing if >50K entries
- `watchfiles.awatch` handles large trees with Rust's `notify` crate (inotify on Linux, ReadDirectoryChanges on Windows)

### 8.6 Network drives
- Performance depends on network latency (stat() requires round-trip)
- Caching: `NodeCacheStore` caches path metadata → re-scan only checks mtime
- Recommendation: use `force_polling=True` for network filesystems (notify may not work)

### 8.7 File renames
- watchfiles detects rename as `DELETE(old_path)` + `ADD(new_path)` — not as a single RENAME event
- **Heuristic rename detection** in downstream stage:
  1. Content hash same (if old hash cached) → RENAME
  2. Mtime + size same (if within tolerance) → RENAME
  3. Directory structure hints (same parent, sequential naming) → RENAME
- Heuristic implemented in `DiffPipeline` stage `DetectRenames`, not in the PathParser itself

### 8.8 Race conditions (file created during scan)
- `os.scandir` + `stat()` may see inconsistent state on live filesystems
- **Mitigation**: stat is called immediately after `scandir` yields each entry
- No locking — the scan is a point-in-time snapshot

### 8.9 Deeply nested directories
- Stack-based BFS (not recursion): no Python recursion limit issues
- Depth limit option: `max_depth: int | None = None` (None = unlimited)

### 8.10 Unicode/encoding in paths
- `os.scandir` returns OS-native paths as `str` (Python handles decoding)
- `path_hash` computed from normalized path string (lowercased, `/` separators)
- Cross-platform: Windows paths normalized to POSIX-style internal representation

## 9. Open questions

### Q1: Should ParsedArtifact be extended or PathArtifact kept separate?

**Answer: Keep separate** (per Option B recommendation above). The two artifact types serve fundamentally different purposes and share no meaningful fields. Conflating them creates:
- `line_span=(0, 0)` special cases in downstream consumers
- Confusion in `ParsedContentCollector` (which sorts and validates by line_span)
- No semantic benefit — there is no stage that processes both types together

### Q2: Should scanner be sync (initial) + async (watching)?

**Answer: Yes.** The two modes are used at different pipeline phases:
- **Sync scan** is called during pipeline initialization (blocking, but bounded)
- **Async watch** is used in long-running "live" mode (pipeline stays active, re-triggers on change)
- The `Scanner ABC` defines both — individual stages choose which to call

Alternative: split into `Scanner` (sync only) and `Watcher` (async only). Rejected because they share configuration and filter logic.

### Q3: How does PathParser interact with existing load.py/DirectoryLoader?

**Answer: PathParser replaces them.** The `DiskFileLoader` / `DirectoryLoader` in `load.py` are the current entry point. The PathParser takes over:
- Scanning (instead of loading)
- Producing path nodes (instead of raw content dicts)
- Feeding into a separate content-reading stage

The old `load.py` can be deprecated and kept for backward compatibility, or removed as part of this change.

### Q4: Should watchfiles be optional?

**Answer: Yes.** `FileSystemScanner(use_watchfiles=False)` runs in one-shot mode:
- `scan_sync()` works without watchfiles
- `watch_async()` yields empty in one-shot mode
- Users who only need single-scan pipelines don't need watchfiles installed
- Watchfiles becomes an optional dependency (`extras_require["watch"] = ["watchfiles"]`)

### Q5: How does the incremental watching trigger pipeline re-execution?

**Answer: Pipeline-level concern, not PathParser's responsibility.** The PathParser produces change events. A higher-level `WatchPipeline` or `DaemonRunner` reads these events and schedules re-execution:
- Option 1: Re-trigger entire pipeline (simplest)
- Option 2: Incremental stage-level re-execution (most efficient)
- Option 3: Hybrid — full re-scan on large change batches, incremental on small

This is deferred to the pipeline orchestration design.

### Q6: What about `.gitignore` support?

**Answer: Future enhancement.** Not in the initial PathParser. Can be added as a `GitignoreFilter(BaseFilter)` that extends the watchfiles filter system. The `Scanner.__init__` can accept an optional filter chain.

## 10. Recommendation

### Artifact approach: **Option B** (PathArtifact dataclass) + **Option C** (Scanner ABC)

Do NOT extend `ParsedArtifact` (Option A). The two systems are architecturally distinct:

| Priority | Decision | Rationale |
|----------|----------|-----------|
| **P0** | PathArtifact is a NEW dataclass | Clean semantics, no dummy fields, no downstream confusion |
| **P0** | Scanner is a NEW ABC parallel to Parser | Different inputs, outputs, and lifecycle — deserves its own contract |
| **P0** | Scan entry point replaces `load.py` | Separation of "what's on disk" from "read content" |
| **P1** | watchfiles is optional | One-shot mode doesn't need it; only incremental watching does |
| **P1** | os.scandir for initial scan | Already optimal (C-level) — watchfiles adds nothing for one-shot |
| **P2** | Pipeline integration via new stages | PathScanStage + TaxonomyNodeCreationStage + modified LoadParseStage |

### watchfiles assessment

**watchfiles meets expectations for its designed purpose** (file watching), but **does NOT meet expectations for filesystem scanning**:

| Expectation | Actual | Impact |
|-------------|--------|--------|
| "Rust-fast scanning" | ❌ No scan API exists | Must use `os.scandir` for initial scan |
| "Fast change detection" | ✅ `awatch()` with Rust notify | Excellent for incremental mode |
| "Filter/ignore support" | ✅ `BaseFilter`, `DefaultFilter` | Reusable for both scan + watch |
| "Cross-platform" | ✅ Windows, macOS, Linux | Works everywhere |

**Bottom line**: watchfiles is the right choice for the **incremental watching** use case. The initial scan uses `os.scandir`, which is already the fastest pure-Python option. The two together form a complete hybrid approach.
