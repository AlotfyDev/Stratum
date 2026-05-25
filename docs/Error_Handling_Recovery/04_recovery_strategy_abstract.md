<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Abstract Recovery Strategy

## Abstract Recovery Strategy (Template)

```python
class RecoveryStrategy:
    """
    Abstract template for all recovery strategies.
    Each concrete strategy implements a specific recovery pattern.
    """
    name: str = ""
    enabled: bool = True
    priority: int = 0  # Lower number = higher priority
    
    @abstractmethod
    def can_handle(self, error: ErrorRecord, policy: RecoveryPolicy) -> bool:
        """Determine if this strategy can handle the given error."""
        ...
    
    @abstractmethod
    def execute(self, error: ErrorRecord, policy: RecoveryPolicy) -> str:
        """
        Execute the recovery strategy.
        Returns: "success", "failed", or "partial".
        """
        ...
    
    @abstractmethod
    def reset(self) -> None:
        """Reset internal state (e.g., circuit breaker state)."""
        ...
    
    def get_metadata(self) -> dict[str, Any]:
        return {"name": self.name, "enabled": self.enabled, "priority": self.priority}
```

<!-- End of section: Abstract Recovery Strategy -->
