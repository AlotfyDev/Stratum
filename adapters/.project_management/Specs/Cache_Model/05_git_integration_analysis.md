# Git Integration for Change Detection — Analysis and Spec

## 1. Problem: Blind File-System Change Detection

The current Cache Model detects changes through two mechanisms:
- **Text hash comparison** (sha256 of file content) — `HashCacheStore`
- **Path string matching** (known vs new paths) — `NodeCacheStore.by_path`

Both operate at the file-system level. They cannot distinguish:

| Event | FS sees | Git knows | Cost of FS-only |
|-------|---------|-----------|-----------------|
| File rename (`git mv`) | DELETE + CREATE | RENAME (R100) | Full recompute of new path node, lost edges |
| Directory rename | N DELETE + N CREATE | N RENAMES | Every file in dir recomputed |
| Branch checkout | Many app/disappear | Commit diff | Full re-scan of all files |
| Commit revert | Content changes | N reversed files | Re-embed old content |
| Detached HEAD | Same files | No branch context | Cannot answer "am I on main?" |
| Untracked files | Visible in scan | Known excluded | Wrongly included in pipeline |

---

## 2. Git Detection Mechanisms

### 2.1 Commit-Level Gate — `git rev-parse HEAD`

The current commit hash is a single fingerprint of the entire repository state.

```
HEAD hash unchanged → no filesystem state changed → entire pipeline is trivially skippable
```

```python
class GitCommitGate:
    """If HEAD hasn't moved, nothing in the repo has changed."""

    COMMIT_STORE_KEY = "last_known_commit"

    def should_run(self, cache_manager: CacheManager) -> bool:
        current = self._get_head_commit()
        last = cache_manager.run_state.get_metadata(self.COMMIT_STORE_KEY)
        if current == last:
            return False
        cache_manager.run_state.set_metadata(self.COMMIT_STORE_KEY, current)
        return True

    def _get_head_commit(self, retries: int = 2) -> str | None:
        import time
        for attempt in range(retries):
            try:
                r = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    capture_output=True, text=True, timeout=5,
                )
                if r.returncode == 0:
                    return r.stdout.strip()
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
            if attempt < retries - 1:
                time.sleep(0.1)  # brief backoff for transient lock contention
        return None
```

**Properties**:
- O(1) — single subprocess call
- Zero false positives: if `HEAD` didn't move, no tracked file changed
- Zero false negatives: if `HEAD` moved, at least one file changed (the commit itself)
- **Cannot detect untracked file changes** — those are invisible to Git

### 2.2 Diff-Based Filter — `git diff --name-status`

Returns `{status}\t{path}` (or `{status}\t{old}\t{new}` for renames).

| Status | Meaning | Cache Mapping |
|--------|---------|---------------|
| `A` | Added | `LifecycleNodeState.CREATED` |
| `M` | Modified | `LifecycleNodeState.UPDATED` |
| `D` | Deleted | `LifecycleNodeState.DELETED` |
| `R###` | Renamed (% similarity) | RENAME — update `source_file`, keep node |
| `C###` | Copied | Copy existing node to new path |

```python
@dataclass
class GitChange:
    status: str           # A, M, D, R, C
    old_path: str | None  # populated for R
    new_path: str         # always populated
    similarity: int | None = None  # for R and C

class GitDiffFilter:
    def get_changes(self, base: str = "HEAD") -> list[GitChange]:
        result = subprocess.run(
            ["git", "diff", "--name-status", "--diff-filter=AMDRC", f"{base}^..{base}"],
            capture_output=True, text=True, timeout=30,
        )
        return [self._parse_line(l) for l in result.stdout.strip().split("\n") if l]

    def _parse_line(self, line: str) -> GitChange:
        parts = line.split("\t")
        status_letter = parts[0][0]
        if status_letter == "R":
            similarity = int(parts[0][1:]) if len(parts[0]) > 1 else 100
            return GitChange("R", parts[1], parts[2], similarity)
        return GitChange(status_letter, None, parts[-1])
```

### 2.3 Similarity Threshold for Renames

`git diff` reports `R` only when `--find-renames` (default 50%) is met. Configurable:

```bash
git diff --name-status --find-renames=80 HEAD~1 HEAD
```

A rename with similarity < threshold appears as `D` + `A` (delete + add). The integration must still handle the `D`+`A` case as a performance optimization (not correctness requirement) — if Git missed the rename, the fallback FS-level handling applies.

### 2.4 Scope Options for `git diff`

| Scope | Command | Use Case |
|-------|---------|----------|
| Since last commit | `HEAD^..HEAD` | Post-commit incremental |
| Since last pipeline run | checkout-specific | Stored commit → current |
| Working tree only | `HEAD` | Pre-commit changes |
| Unstaged + untracked | `HEAD` + `ls-files -o` | Dirty working tree |

### 2.5 Supplementary Git Commands

| Command | Purpose |
|---------|---------|
| `git rev-parse HEAD` | Get current commit hash |
| `git symbolic-ref HEAD` | Get current branch (detects detached HEAD) |
| `git ls-files` | List all tracked files (excludes ignored) |
| `git ls-files -o --exclude-standard` | List untracked, non-ignored files |
| `git hash-object <file>` | Get Git's object hash for a file |
| `git status --porcelain` | Unified working-tree status |

---

## 3. Integration Points in the Existing Cache Model

### 3.1 Store-Level: One New Store — `GitChangeStore`

Git commit hash and branch are persisted via `RunStateStore.get_metadata()`/`set_metadata()` (see Spec 02), so no separate `GitCommitStore` is needed. The commit gate is a lightweight check against RunStateStore metadata.

**RunStateStore metadata keys for Git:**

| Key | Type | Set by | Description |
|-----|------|--------|-------------|
| `git_last_known_commit` | `str` | GitCommitGate | HEAD hash from last successful run |
| `git_last_known_branch` | `str` | GitCommitGate | Branch name from last successful run |
| `git_last_scan_timestamp` | `float` | CacheManager.save_checkpoint | When the last git diff was run |

**GitChangeStore** (caches the diff result for the current commit transition):
```
Category: ephemeral, lives only for one pipeline invocation
Data:
  changes: dict[str, GitChange]   # path → change
  renames: list[tuple[str, str]]  # (old_path, new_path)
  deleted: set[str]
  created: set[str]
  modified: set[str]
Match: by absolute path (shared index with NodeCacheStore.by_path)
```

### 3.2 Stage-Level: `_GitDiffStage`

Inserted before `CacheFilterStage` in the pipeline order:

```
[Pipeline Start]
    ↓
[Stage 0: GitCommitGate] — commit hash gate (skip entire pipeline)
    ↓ if changed
[Stage 1: GitDiffStage] — NEW: run git diff, produce change list
    ↓
[Stage 2: CacheFilterStage] — existing: cross-ref against NodeCacheStore
    ↓
[Stage 3: TaxonomyLoadStage / ParseAndCollectStage]
    ↓
[Stage 4: EmbedStage (wrapped in CachedEmbeddingAdapter)]
    ↓
[Stage 5: TaxonomyDiffStage] — existing: lifecycle states for Kuzu
    ↓
[Stage 6: TaxonomyGraphStorageStage]
```

### 3.3 Two-Way Data Flow

```
GitDiffStage produces:
  payload["git_changes"]: dict[str, GitChange]    # file path → change
  payload["git_commit"]: str                       # HEAD commit
  payload["git_renames"]: list[tuple[str, str]]    # (old, new) renames

CacheFilterStage consumes:
  payload["git_changes"] — to decide which paths to filter
  If Git says "rename old.md → new.md":
    - Skip "new.md creates new node" (node exists, just path changed)
    - Update NodeCacheStore.by_path index: remove old, add new
    - Mark node as "path_updated" (not CREATED)

TaxonomyDiffStage consumes:
  payload["git_changes"] — to set lifecycle states more accurately
  If Git says "rename":
    - node_lifecycle_states[node_id] = "path_updated" (new state)
  If Git says "delete":
    - node_lifecycle_states[node_id] = DELETED (same as before)
```

---

## 4. Rename Handling — The Biggest Win

### 4.1 Why This Matters

Each `TaxonomyNode` in Kuzu carries a `source_file` property (`taxonomy_graph_storage.py:39`). The entire node — UUID, edges, classifications, embeddings — is tied to this file path.

In a rename without Git:
1. Pipeline sees new path `new.md` → creates a **new** `TaxonomyNode` with new UUID → new embeddings → new edges
2. Pipeline sees old path `old.md` gone → marks old node DELETED → edges removed
3. **Result**: The "same content at a new path" is treated as an entirely different concept

### 4.2 With Git: Update in Place

```
Kuzu operation on rename (old.md → new.md):

MATCH (n:TaxonomyNode {source_file: 'old.md'})
SET n.source_file = 'new.md'
RETURN n.id, n.name, n.embedding  ← all preserved

No edge recomputation needed.
No embedding recomputation needed.
No classification changes.
```

### 4.3 Impact Table for Rename Detection

| Component | Without Git | With Git |
|-----------|-------------|----------|
| UUID | New generated | Preserved |
| Embedding | Re-computed (ONNX) | Preserved (cache hit) |
| Edges (CONTAINS, DEPENDS_ON, etc.) | Re-created | Preserved |
| NodeType classification | Re-evaluated | Preserved |
| Kuzu writes | 1 DELETE + 1 CREATE | 1 SET property |
| `NodeCacheStore.by_path` | 1 remove + 1 insert | 1 key update |
| `HashCacheStore` | Old path hash removed, new inserted | Content hash unchanged → cache hit |
| Downstream consumers | See new UUID, broken continuity | See same UUID, seamless |

### 4.4 Directory Renames

A directory rename (e.g., `src/old_lib/` → `src/new_lib/`) affects every file within it. With Git's rename detection:

```
R100    src/old_lib/a.py    src/new_lib/a.py
R100    src/old_lib/b.py    src/new_lib/b.py
R100    src/old_lib/c.py    src/new_lib/c.py
```

Each file is a separate R status line. All are handled identically to single-file renames — update `source_file` per row. No bulk query needed (though a bulk `UNWIND` in Kuzu is more efficient for large renames).

---

## 5. Three Integration Levels

### Level 1: Commit Gate Only

**What**: Check if `git rev-parse HEAD` changed since last run. If unchanged, skip pipeline.

**Changes to codebase**:
- Add `GitCommitGate` class in `adapters/cache/_stages/git_gate.py`
- Two metadata keys in RunStateStore: `git_last_known_commit`, `git_last_known_branch`
- Pipeline entry point checks gate before any stage runs

**Trade-offs**:
| Pro | Con |
|-----|-----|
| Trivial (1 subprocess call, 1 string compare) | Misses untracked files |
| Catches ~90% of "nothing changed" cases | Misses working-tree-only edits |
| No integration with remaining cache stores | Cannot detect renames |
| Zero risk, easy to fallback | |

**Lines of code**: ~30

### Level 2: Diff Filter — Rename-Aware

**What**: Add `GitDiffStage` that runs `git diff --name-status` and produces `GitChange` objects. `CacheFilterStage` uses these to skip unchanged paths, and `TaxonomyDiffStage` uses them for rename detection.

**Changes to codebase**:
- New `adapters/cache/_stages/git_diff.py` — `GitDiffStage`
- New `adapters/cache/_models/git_change.py` — `GitChange` dataclass
- Update `CacheFilterStage.execute()` to consume `payload["git_changes"]`
- Update `_TaxonomyDiffUnit.process()` to set `"path_updated"` lifecycle for renames
- Handle `source_file` update in `_TaxonomyNodeInsertUnit` or a new `_GitRenameUnit`
- Add `GitChangeStore` to `CacheManager`

**Trade-offs**:
| Pro | Con |
|-----|-----|
| Rename detection saves full rebuilds | Requires Git CLI available |
| Reduces pipeline invocations by diff-based pruning | `git diff` output parsing is stateful |
| Works with existing lifecycle states | Directory renames still O(N) but each is trivial |
| Degrades gracefully if git fails | |

**Lines of code**: ~150

### Level 3: Full Git Awareness

**What**: All of Level 2, plus:
- Track working-tree changes (`git status --porcelain`) for pre-commit pipeline runs
- Use `git ls-files` to list tracked files instead of filesystem glob
- Use `git hash-object` as an alternative to `sha256(file_content)` — avoids re-reading files Git already hashed
- Store branch name + commit for context-aware caching (different branches = different cache namespaces)
- Detect detached HEAD (no branch context → restrict cache behavior)

**Changes to codebase**:
- `GitFilePathResolver` — replaces filesystem glob with `git ls-files` for known paths
- `GitHashFallback` — tries `git hash-object` before reading+sha256
- Cache namespace by branch: separate `NodeCacheStore` per branch to avoid cross-branch pollution
- `GitStatusStage` — runs `git status --porcelain` to detect dirty working tree
- Handle Git LFS files (pointer files vs actual content)

**Trade-offs**:
| Pro | Con |
|-----|-----|
| Full accuracy: knows exactly what's tracked/untracked/ignored | Complex: ~500 LoC |
| Branch-aware cache isolation prevents stale nodes across branches | Risk of cache explosion with many branches |
| No filesystem I/O for hash computation (uses git index) | Tight coupling to Git; harder to test |
| Catches all file states (staged, unstaged, untracked) | |

**Lines of code**: ~500+

---

## 6. Fallback Strategy

### 6.1 Graceful Degradation Chain

```
Git CLI available + Git repo
    → Level 2/3 integration (preferred)
    ↓ (git subprocess fails)
GitPython library available
    → Use GitPython (pure Python git reader)
    ↓ (not installed)
Git repo but no tooling
    → Parse .git/HEAD and .git/index directly
    ↓ (not a git repo)
No Git available
    → File-system stat + text hash (current behavior)
```

### 6.2 Detection at Pipeline Init

```python
class GitDetector:
    """Detect whether Git integration is possible."""

    @staticmethod
    def check(repo_root: str) -> GitAvailability:
        # Level 1: git CLI
        try:
            r = subprocess.run(
                ["git", "rev-parse", "--git-dir"],
                cwd=repo_root, capture_output=True, timeout=5,
            )
            if r.returncode == 0:
                return GitAvailability.CLI_AVAILABLE
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

        # Level 2: GitPython
        try:
            import git
            repo = git.Repo(repo_root, search_parent_directories=True)
            if not repo.bare:
                return GitAvailability.GITPYTHON_AVAILABLE
        except ImportError:
            pass

        # Level 3: .git directory
        git_dir = os.path.join(repo_root, ".git")
        if os.path.isdir(git_dir) or os.path.isfile(git_dir):
            return GitAvailability.REPO_ONLY

        return GitAvailability.NOT_AVAILABLE
```

### 6.3 Config-Driven Mode Selection

```python
@dataclass
class GitIntegrationConfig:
    enabled: bool = True                         # Master switch
    mode: str = "auto"                           # "auto" | "commit_gate" | "diff" | "full" | "off"
    fallback_to_fs: bool = True                  # If git fails, use FS cache
    rename_similarity_threshold: int = 50        # Passed to --find-renames
    include_untracked: bool = False               # Whether to scan untracked files
```

Auto-mode selects the highest available level:
1. `GitAvailability.CLI_AVAILABLE` → `mode = "diff"` (Level 2, can upgrade to "full" if configured)
2. `GitAvailability.GITPYTHON_AVAILABLE` → `mode = "commit_gate"` (Level 1, pure Python)
3. `GitAvailability.REPO_ONLY` → `mode = "commit_gate"` (parses `.git/HEAD`)
4. `GitAvailability.NOT_AVAILABLE` → `mode = "off"` (FS-only)

---

## 7. Integration with the Kuzu Graph Store

### 7.1 Rename in Kuzu: Update `source_file`

Current Kuzu schema (`taxonomy_graph_storage.py:33-41`):
```sql
CREATE NODE TABLE TaxonomyNode (
    id STRING, uuid STRING,
    name STRING, description STRING,
    source_file STRING,         -- ← rename target
    embedding FLOAT[384],
    lifecycle_state STRING,
    PRIMARY KEY (id)
)
```

On rename detection, the Kuzu operation is:
```cypher
MATCH (n:TaxonomyNode {source_file: $old_path})
SET n.source_file = $new_path
```

This preserves all relationships (`has_node_type`, `has_domain`, `has_status`, and any `RelationType` edges). The node's UUID stays the same, so all edge references remain valid.

### 7.2 Bulk Rename Optimization

For N files renamed in the same diff:
```cypher
UNWIND $rename_pairs AS pair
MATCH (n:TaxonomyNode {source_file: pair.old})
SET n.source_file = pair.new
```

This is a single Kuzu transaction for the entire rename set.

### 7.3 New Lifecycle State: `PATH_UPDATED`

The `LifecycleNodeState` enum (`taxonomy_diff.py:13-18`) gains a new member:

```python
class LifecycleNodeState(str, Enum):
    CREATED = "created"
    ACTIVE = "active"
    UPDATED = "updated"
    PATH_UPDATED = "path_updated"   # NEW: file renamed but content unchanged
    DEPRECATED = "deprecated"
    DELETED = "deleted"
```

`PATH_UPDATED` signals to `_TaxonomyNodeInsertUnit`:
- Skip embedding recomputation (content hasn't changed)
- Update `source_file` only
- Do NOT update `embedding` or `description`
- Preserve all existing relationships

### 7.4 NodeCacheStore Index Updates on Rename

```python
def handle_rename(self, old_path: str, new_path: str) -> str | None:
    """Update by_path index for a renamed file. Returns node UUID or None."""
    uuid = self.by_path.get(old_path)
    if uuid is None:
        return None
    # Update the entry's source_file
    entry = self._nodes[uuid]
    entry.source_file = new_path
    entry.lifecycle_state = "path_updated"
    # Update indexes
    del self.by_path[old_path]
    self.by_path[new_path] = uuid
    return uuid
```

---

## 8. Pipeline Integration Flow (Complete)

```
Pipeline.invoke(mode="incremental")
│
├─ [CacheManager.initialize]
│   ├─ seed_from_kuzu()
│   └─ GitDetector.check(repo_root)  →  availability level
│
├─ [GitCommitGate.should_run()]  ← Level 1 check
│   ├─ HEAD unchanged?  →  return early (skip entire pipeline)
│   └─ HEAD changed?    →  continue
│
├─ [GitDiffStage]  ← Level 2 check
│   ├─ git diff --name-status HEAD~1..HEAD
│   ├─ parse → GitChange[] (A, M, D, R)
│   ├─ payload["git_changes"] = {...}
│   ├─ payload["git_renames"] = [(old, new)]
│   └─ payload["git_commit"] = current HEAD
│
├─ [CacheFilterStage]  ← existing, now Git-aware
│   ├─ paths in git_changes with status A, M → process (CREATED, UPDATED)
│   ├─ paths in git_changes with status R → PATH_UPDATED, update by_path
│   ├─ paths in git_changes with status D → DELETED
│   └─ paths NOT in git_changes → SKIP (no FS change)
│
├─ [TaxonomyLoadStage / ParseAndCollectStage]
│   └─ Only loads files marked as CREATED, UPDATED, PATH_UPDATED
│
├─ [EmbedStage]
│   └─ Only embeds CREATED, UPDATED (not PATH_UPDATED — content unchanged)
│
├─ [TaxonomyDiffStage]  ← existing, now Git-aware
│   └─ Integrates git_renames to set PATH_UPDATED lifecycle state
│
├─ [TaxonomyGraphStorageStage]
│   ├─ TaxonomyNodeInsertUnit:
│   │   ├─ CREATED  → INSERT new node
│   │   ├─ UPDATED  → UPDATE node (content changed)
│   │   ├─ PATH_UPDATED → UPDATE source_file only
│   │   └─ DELETED  → DELETE node
│   └─ Updates source_file in Kuzu for PATH_UPDATED nodes
│
└─ [CacheManager.save_checkpoint]
    └─ Persists last_known_commit to RunStateStore
```

---

## 9. Edge Cases

### 9.1 Amended Commit (`git commit --amend`)

`git rev-parse HEAD` returns a new hash even if the tree is identical to the pre-amended commit. This causes a false-positive "change detected". Mitigation: compare tree hash (`git rev-parse HEAD^{tree}`) before proceeding to diff.

```python
def tree_changed(self, last_tree: str | None) -> bool:
    current_tree = subprocess.run(
        ["git", "rev-parse", "HEAD^{tree}"],
        capture_output=True, text=True,
    ).stdout.strip()
    return current_tree != last_tree
```

### 9.2 Detached HEAD

`git symbolic-ref HEAD` fails. The pipeline should still work (commit-based diff is sufficient) but cache-by-branch is unavailable. Log a warning.

### 9.3 Shallow Clone

`git diff HEAD~1..HEAD` may fail if `HEAD~1` is not in the shallow history. Use `git diff --name-status HEAD` (compare against tree) as fallback.

### 9.4 Git LFS

Files tracked by Git LFS contain pointer files (small text) rather than actual content. `git hash-object` and filesystem sha256 will disagree. The pipeline must detect LFS and read the actual file from `.git/lfs/objects/` or use `git lfs smudge`.

Detection: check for `.gitattributes` containing `filter=lfs`.

### 9.5 Sparse Checkout

Only a subset of files are on disk. `git ls-files` is accurate (reflects the sparse checkout mask) but `filesystem glob` is not. Git integration must trust `git ls-files` over `os.walk`.

### 9.6 Large Rename Sets (1000+ files)

`git diff --name-status` output can be large. Single subprocess call is fine, but parsing 1000+ rename pairs should be streamed, not loaded into memory all at once. Use `text=True` and iterate stdout line-by-line.

### 9.7 Binary Files

`git diff --name-status` handles binary files correctly (R status for renames, M for modified). Binary file content hashes are computed on raw bytes. No special handling needed.

---

## 10. Phase 1 vs Phase 2 Recommendations

### Phase 1: Level 1 + Level 2 (Commit Gate + Diff Filter)

| Component | Priority | Rationale |
|-----------|----------|-----------|
| `GitCommitGate` | P0 | 90% of incremental runs see no change. This gate makes those runs instant. |
| `GitDiffFilter` | P0 | Rename detection is the top savings opportunity. Without it, directory renames cause worst-case behavior. |
| `PATH_UPDATED` lifecycle state | P0 | Required to express rename in the existing lifecycle model. |
| `NodeCacheStore.handle_rename()` | P0 | Update `by_path` index on rename. |
| Kuzu `UPDATE source_file` | P0 | Minimal Kuzu change. |
| Fallback to FS cache | P0 | When git unavailable, existing path_hash + content_hash handles correctness (just slower). |

### Phase 2: Level 3 (Full Git Awareness)

| Component | Priority | Rationale |
|-----------|----------|-----------|
| `git ls-files` as file list | P1 | Eliminates unnecessary filesystem glob of ignored directories (node_modules, .git). |
| `git hash-object` fallback | P1 | Avoids reading files Git has already hashed. Saves I/O on large repos. |
| Branch-aware cache namespacing | P2 | Low benefit until multi-branch pipeline runs are common. |
| Working-tree change detection | P2 | `git status --porcelain` for pre-commit runs. Useful but not yet needed. |
| Git LFS handling | P2 | Niche. Required only when LFS files appear in the pipeline. |
| Detached HEAD handling | P3 | Rare in pipeline usage. Log warning and proceed. |

### Not Recommended (Out of Scope)

| Feature | Reason |
|---------|--------|
| `git blame` for authorship tracking | Not core to change detection. Separate feature. |
| Git hook integration (pre-commit, post-commit) | Pipeline is scheduled, not event-driven. Phase 2 watcher covers this differently. |
| `.gitignore` parsing by the pipeline | Git's `--exclude-standard` already handles this via `git ls-files`. |
| Merge conflict detection | Conflicts appear as modified files in `git diff`. No separate handling needed. |

---

## 11. Summary of Key Findings

1. **Rename detection is the killer feature**: A file rename causes 2 ops (DELETE + CREATE) in the FS-only model but 1 path update in the Git-aware model. For a directory rename with 100 files, this is 200 ops vs 100 path updates — and more importantly, the 100 path updates preserve all edges, embeddings, and relationships.

2. **Commit gate is nearly free**: A single `git rev-parse HEAD` call (~5ms) can skip the entire pipeline for ~90% of incremental runs. This is the highest-ROI integration point.

3. **Integration is additive, not invasive**: The existing 6-store Cache Model is unchanged. Git integration adds 2 stores (GitCommitStore, GitChangeStore) and 1 stage (GitDiffStage). The existing `CacheFilterStage` and `TaxonomyDiffStage` are modified to consume new payload keys but their core logic is unchanged.

4. **Fallback is safe**: When Git is unavailable, the pipeline reverts to file-system stat + text hash. Results are equivalent, just slower. No correctness loss.

5. **One new lifecycle state**: `PATH_UPDATED` slots into the existing `LifecycleNodeState` enum and flows through `_ClassifyUnit` and `_TaxonomyNodeInsertUnit` without structural changes.

6. **Kuzu impact is minimal**: Renames require a single `SET n.source_file = $new_path` per node. No DDL changes. No schema migration. No new tables.

---

## Appendix A: File Manifest

| File | Phase | Purpose |
|------|-------|---------|
| `adapters/cache/_models/git_change.py` | 1 | `GitChange` dataclass, `GitAvailability` enum |
| *(RunStateStore metadata keys)* | 1 | Persist last-known commit via `set_metadata()` |
| `adapters/cache/_stores/git_change_store.py` | 1 | Ephemeral store for current diff results |
| `adapters/cache/_stages/git_gate.py` | 1 | `GitCommitGate` stage |
| `adapters/cache/_stages/git_diff.py` | 1 | `GitDiffStage` — `git diff --name-status` |
| `adapters/cache/_detector.py` | 1 | `GitDetector.check()` — detect Git availability |
| `adapters/stages/taxonomy_diff.py` | 1 | Add `PATH_UPDATED` to `LifecycleNodeState` enum |
| `adapters/cache/_stages/git_status.py` | 2 | `GitStatusStage` — working tree changes |
| `adapters/cache/_path_resolver.py` | 2 | `GitFilePathResolver` — `git ls-files` bridge |

## Appendix B: Key Risks

| Risk | Likelihood | Mitigation |
|------|-----------|------------|
| `git diff` on large repo takes >30s | Low | Timeout + fallback to FS-only |
| Git not installed on edge deployment | Medium | Fallback is always FS-only (correct) |
| Shallow clone breaks `HEAD~1` | Low | Fallback to `HEAD` tree comparison |
| LFS pointer file hash mismatch | Low | Detect LFS, read actual file |
| Branch switch mid-pipeline | Very Low | Pipeline is single-threaded; detect on init |

## Appendix C: Performance Projections

| Scenario | FS-only | Git Level 1 (gate) | Git Level 2 (diff) | Git Level 3 (full) |
|----------|---------|-------------------|-------------------|-------------------|
| No changes (idle repo) | ~500ms (stat all files) | ~10ms (rev-parse) | ~10ms | ~10ms |
| 1 file modified | ~500ms | ~500ms | ~200ms (diff faster than full scan) | ~100ms |
| 1 file renamed | ~1500ms (delete+create) | ~1500ms | ~100ms (path update only) | ~50ms |
| Directory renamed (50 files) | ~60s (50 delete+create) | ~60s | ~2s (50 path updates) | ~500ms |
| New branch checkout | ~10s (full re-scan) | ~10s | ~1s (single diff) | ~800ms |

Assumptions: 10K file repo, SSD, Kubernetes node with Git CLI, ONNX model warm.
