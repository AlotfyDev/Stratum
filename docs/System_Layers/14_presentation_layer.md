# Presentation Domain

The Presentation layer is a **thin, logic-free interface** that delegates all work to the business layer.

## Architecture Principle

```
Presentation Layer (CLI/API/GUI)
        ↓
   Business Layer (FileSystemRegistry, Scanner, Insights)
        ↓
   Infrastructure Layer (Persistence Adapters, Cache Adapters)
```

**Rules:**
- Presentation layer **MUST NOT** contain business logic
- Presentation layer **ONLY** handles: input parsing, validation, formatting output, error display
- All business operations go through `FileSystemRegistry` and use cases
- Presentation layer is **pluggable** - we can add API or GUI later without touching business logic

## CLI Interface

```python
class CLIPresenter:
    """
    Lightweight CLI wrapper around business logic.
    Uses dependency injection to access business services.
    """
    
    def __init__(self, registry: FileSystemRegistry, scanner: FileSystemScanner, insights: InsightsEngine): ...
    
    def scan(self, starting_point: str, max_depth: int | None = None, include_hidden: bool = False) -> int:
        """
        CLI command: scan a directory.
        Delegates to FileSystemScanner.scan().
        Returns exit code.
        """
        ...
    
    def show_layers(self, format: str = "table") -> int:
        """Display layer information in various formats."""
        ...
    
    def show_context(self, context_name: str, format: str = "json") -> int: ...
    
    def find_similar(self, file_path: str, threshold: float = 0.8) -> int: ...
    
    def export(self, output_path: str, format: str = "json") -> int:
        """Export registry to artifact format."""
        ...
    
    def show_graph_stats(self) -> int: ...
```

## Input/Output Contracts

**Input Models** (Pydantic, used by CLI for validation only):
```python
class ScanCommandInput(BaseModel):
    starting_point: str = Field(..., description="Absolute path to scan root")
    max_depth: Optional[int] = None
    include_hidden: bool = False
    follow_symlinks: bool = False
    
class ExportCommandInput(BaseModel):
    output_path: str
    format: str = "json"
    include_embeddings: bool = False
```

**Output Models** (Pydantic, used to format output consistently):
```python
class ScanResultOutput(BaseModel):
    files_scanned: int
    folders_scanned: int
    layers_created: int
    duration_seconds: float
    errors: list[str] = []

class SimilarityResultOutput(BaseModel):
    source_file: str
    similar_files: list[tuple[str, float]]  # (path, similarity_score)
```

## Error Handling in Presentation Layer

```python
class PresentationError(Exception):
    """Errors specific to presentation layer (formatting, display issues)."""
    pass

def handle_business_error(error: Exception) -> tuple[int, str]:
    """
    Map business/infrastructure errors to user-friendly CLI messages.
    Returns (exit_code, message).
    """
    if isinstance(error, FileNotFoundError):
        return (1, f"Starting point not found: {error.filename}")
    elif isinstance(error, PermissionError):
        return (1, f"Permission denied: {error.filename}")
    elif isinstance(error, CacheError):
        return (0, f"Warning: Cache operation failed, continuing without cache.")
    else:
        return (1, f"Unexpected error: {str(error)}")
```
