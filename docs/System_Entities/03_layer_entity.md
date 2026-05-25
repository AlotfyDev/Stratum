# Layer Entity

Each depth level in the file system is represented as an independent `Layer` entity.

```python
class Layer(VersionedMixin):
    depth: int
    name: str
    file_count: int = 0
    folder_count: int = 0
    total_size: int = 0
    node_ids: list[UUID] = []
    insights: dict[str, Any] = {}
    
    def compute_stats(self, registry: "FileSystemRegistry") -> dict[str, Any]: ...
    def add_insight(self, key: str, value: Any) -> None: ...
    def add_node(self, node_id: UUID) -> None: ...
    def remove_node(self, node_id: UUID) -> None: ...
```
