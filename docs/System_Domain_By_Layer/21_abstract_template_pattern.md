# Abstract / Template Pattern Across Architecture

كل فئة رئيسية في السيستم ليها **طبقة تجريدية (Abstract Base)** تُعرّف العقد (contract)، و**تطبيقَات ملموسة (Concrete Implementations)** تُنفّذ العقد بطرق مختلفة حسب الطبيعة.

## 1. Content Layer

| Abstract Base | Concrete Implementations |
|--------------|-------------------------|
| `ContentBase` | `TextContent`, `CodeContent`, `MarkupContent`, `DataContent`, `BinaryContent`, `ImageContent` |

- كل نوع محتواه مختلف: parsing, hashing, preview, validation
- Factory pattern يختار النوع المناسب من الـ extension
- قابل للتوسع: أي مشروع خارجي يضيف `ContentBase` subclass خاص بيه

## 2. Persistence Layer

| Abstract Base | Concrete Implementations |
|--------------|-------------------------|
| `PersistenceAdapter` (ABC) | `DiskFileAdapter`, `GraphDBAdapter`, `RelationalDBAdapter`, `NoSQLAdapter` |

- Zero coupling لأي provider
- كل adapter يتعامل مع الـ serialization بتاعه

## 3. Cache Layer

| Abstract Base | Concrete Implementations |
|--------------|-------------------------|
| `CacheAdapter` (ABC) | `InMemoryLRUCache`, `TieredCache`, `GraphCacheAdapter`, `EmbeddingCacheAdapter` |

- كل cache adapter له استراتيجية مختلفة (LRU, tiered, content-hash invalidation)

## 4. Node Layer (Future)

| Abstract Base | Concrete Implementations |
|--------------|-------------------------|
| `FileSystemNode` | `ContentNode`, `FolderNode`, `StartingPointNode` |

- بالفعل موجودة كـ inheritance hierarchy

## 5. Presentation Layer (Future)

| Abstract Base | Concrete Implementations |
|--------------|-------------------------|
| `Presenter` (ABC) | `CLIPresenter`, `APIPresenter`, `GUIPresenter` |

- كل presenter يتعامل مع formatting و input/output بطريقة مختلفة

## 6. Path Layer (Future)

| Abstract Base | Concrete Implementations |
|--------------|-------------------------|
| `PathBase` | `WindowsPath`, `PosixPath`, `CrossPlatformPath` |

- كل implementation يتعامل مع path separators و normalization بطريقة مختلفة

## Benefits

1. **Open/Closed Principle** — إضافة نوع جديد بدون تعديل الموجود
2. **Polymorphism** — كل component يتعامل مع الـ abstract base، مش concrete type
3. **Standalone Reuse** — كل concrete class يشتغل لوحده في أي مشروع تاني
4. **Testability** — تقدر تستبدل أي implementation بـ mock في الـ tests
5. **Clear Contract** — الـ abstract base يوثّق كل operations المطلوبة
