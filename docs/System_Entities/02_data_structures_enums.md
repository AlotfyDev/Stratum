# Data Structures: Enums & VersionedMixin

## Enums

```python
class NodeState(str, Enum):
    CREATED = "created"
    RECENTLY_UPDATED = "recently_updated"
    RENAMED = "renamed"
    DELETED = "deleted"
    MOVED = "moved"
    UNCHANGED = "unchanged"

class OSPlatform(str, Enum):
    WINDOWS = "windows"
    POSIX = "posix"
    MACOS = "macos"
```

## VersionedMixin

```python
class VersionedMixin(BaseModel):
    version: int = 1
    state: NodeState = NodeState.CREATED
    last_modified: datetime = Field(default_factory=datetime.now)
    
    def bump_version(self, reason: str = "") -> None:
        """Increment version and update timestamp."""
        self.version += 1
        self.last_modified = datetime.now()
        
    def mark_state(self, state: NodeState) -> None:
        """Transition to a new state."""
        self.state = state
        self.bump_version()
```
