# Error Handling & Recovery — Overview

Detailed taxonomy, recovery strategies, pipeline, and edge-case handlers are documented in [Error_Handling_Recovery/](Error_Handling_Recovery/). This page provides a summary of actual patterns found in the codebase.

## Philosophy

- **No silent failures at the API boundary** — adapters and pipelines surface exceptions to callers.
- **Graceful degradation inside stages** — non-critical errors are caught and logged; the stage continues with best-effort results.
- **Structured separation** — error taxonomy is enum-based (severity, category, source, fail-mode); recovery is driven by typed strategies.

## Stage-Level Patterns

Each stage follows a simple `try/except` or guard-check pattern internally:

```python
# PathScanStage — PermissionError skipped silently
try:
    with os.scandir(current_path) as entries:
        ...
except PermissionError:
    continue                          # Skip inaccessible dirs, do not fail

# DiskFileLoader — read failures skipped silently
try:
    text = filepath.read_text(encoding="utf-8", errors="ignore")[:1000]
except Exception:
    continue                          # Skip unreadable file
```

Stage `.execute()` itself has **no error wrapping** — exceptions propagate to the pipeline.

## Pipeline-Level Error Handling

Pipelines iterate stages sequentially; exceptions bubble up unhandled:

```python
class PathPipeline(Pipeline):
    def run(self, input_data=None, /):
        payload = {"source": self._root_dir}
        for stage in self.stages:
            payload = stage.execute(payload)  # No try/except here
        return ...
```

If a stage fails, the pipeline aborts. There is **no automatic rollback** of partial stage execution. The calling code must handle `PipelineError` and decide on recovery.

## Error Categories (Defined but Not Fully Implemented in Code)

| Category | Description | Code Coverage |
|----------|-------------|--------------|
| `SCAN` | Directory traversal / file discovery | Partial — `PermissionError` handled |
| `PERSISTENCE` | Save/load/delete from storage | Not yet in code |
| `CACHE` | Cache get/set/invalidation | Not yet in code |
| `PIPELINE` | Stage execution errors | Unhandled in current code |
| `QUERY` | Query parsing / execution | Not yet in code |
| `DISCOVERY` | Semantic discovery / relations | Not yet in code |

## Retry Logic

Retries are used in `GitDetector`:

```python
@staticmethod
def get_head_commit(repo_root: str, retries: int = 2) -> str | None:
    for attempt in range(retries):
        try:
            r = subprocess.run(["git", "rev-parse", "HEAD"], ...)
            if r.returncode == 0:
                return r.stdout.strip()
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        if attempt < retries - 1:
            time.sleep(0.1)
    return None
```

## PermissionError Handling

`PathScanner.scan()` uses DFS with `os.scandir` and catches `PermissionError` per-directory, allowing the scan to continue past inaccessible folders.

## Recovery

The [Error_Handling_Recovery](Error_Handling_Recovery/) subdirectory defines a full recovery framework:

1. **RecoveryPipeline** — detect -> classify -> select -> execute -> verify -> log
2. **Concrete Strategies** — retry, circuit breaker, fallback, graceful degradation
3. **State Recovery** — corruption detection, snapshot rollback, partial scan recovery
4. **RecoveryPolicy** — declarative mapping of error conditions to recovery strategies

See [Error_Handling_Recovery/00_overview.md](Error_Handling_Recovery/00_overview.md) for the full specification.
