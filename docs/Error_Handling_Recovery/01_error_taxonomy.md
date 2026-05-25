<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Error Taxonomy

## Enums

```python
class ErrorSeverity(str, Enum):
    CRITICAL    = "critical"      # System cannot proceed; immediate intervention required
    FATAL       = "fatal"         # Non-recoverable; process must terminate
    RECOVERABLE = "recoverable"   # Can be auto-recovered with a strategy
    WARNING     = "warning"       # Non-critical; logged and reported
    INFO        = "info"          # Informational; diagnostic tracking only


class ErrorCategory(str, Enum):
    SCAN        = "scan"          # Errors during directory traversal / file discovery
    PERSISTENCE = "persistence"   # Errors during save/load/delete from storage
    CACHE       = "cache"         # Errors during cache get/set/invalidation
    PIPELINE    = "pipeline"      # Errors during pipeline stage execution
    QUERY       = "query"         # Errors during query parsing, resolution, or execution
    DISCOVERY   = "discovery"     # Errors during semantic discovery or relation building


class ErrorSource(str, Enum):
    FILESYSTEM = "filesystem"     # Permission denied, broken symlink, disk full, I/O error
    NETWORK    = "network"        # Connection timeout, DNS failure, API unavailable
    MEMORY     = "memory"         # Out of memory, buffer overflow, streaming limit
    MODEL      = "model"          # Embedding model unavailable, encoding failure
    CONFIG     = "config"         # Invalid configuration, missing required setting


class FailMode(str, Enum):
    FAIL_FAST = "fail_fast"       # Abort immediately on error; surface to caller
    FAIL_SAFE = "fail_safe"       # Degrade gracefully; continue with fallback
```

<!-- End of section: Error Taxonomy -->
