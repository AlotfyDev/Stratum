# State Machine Flow

```
CREATED → RECENTLY_UPDATED → RENAMED → DELETED
                ↓
            UNCHANGED (stable)
                ↓
        RECENTLY_UPDATED (on modification)
```
