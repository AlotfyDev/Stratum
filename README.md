# File System Layered Graph

Python-based file system analyzer that builds a layered graph representation using Pydantic data structures.

## Features

- Layered directory structure analysis
- Pydantic-validated data models
- Cross-platform path handling (Windows/Linux/macOS)
- Relative path computation between any two nodes
- Extensible layer insights and analytics
- Parent chain tracking (linked-list style)
- Sibling and children navigation

## Quick Start

```python
from src.scanner import FileSystemScanner
from src.models.registry import FileSystemRegistry

config = ScanConfig(
    root_path="D:/path/to/analyze",
    max_depth=5,
    include_hidden=False
)

registry = FileSystemScanner(config).scan()
```

## Documentation

See `docs/architecture.md` for the full architecture specification.
