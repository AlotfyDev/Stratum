# Content Component

Content is **not a single thing** — it represents fundamentally different natures (text, code, binary, markup, data, images, etc.). Each nature has its own loading, parsing, hashing, and analysis requirements.

Therefore, the Content system is built on:
1. **Template/Abstract Base** — defines the contract all content types must fulfill
2. **Concrete Specialized Classes** — one per content nature
3. **Standalone Design** — usable independently by other projects

## Enums

```python
class ContentEncoding(str, Enum):
    UTF8 = "utf-8"
    ASCII = "ascii"
    LATIN1 = "latin-1"
    BINARY = "binary"
    BASE64 = "base64"

class FileType(str, Enum):
    TEXT = "text"
    CODE = "code"
    BINARY = "binary"
    MARKUP = "markup"
    DATA = "data"
    IMAGE = "image"
    ARCHIVE = "archive"
    UNKNOWN = "unknown"
```

## Abstract Base (Template)

This is the **foundation** — every concrete content type must implement this contract. It defines the common interface while leaving nature-specific behavior abstract.

```python
class ContentBase(VersionedMixin):
    """
    Abstract template for all content types.
    
    Every content nature (text, code, binary, markup, data, image, ...)
    must subclass this and implement the abstract methods.
    
    Designed to be standalone — usable by any project that needs
    to handle file content in a uniform, extensible way.
    """
    file_id: UUID
    raw_data: Optional[bytes] = None
    content_hash: str = ""
    content_size: int = 0
    mime_type: Optional[str] = None
    last_content_read: Optional[datetime] = None
    
    # Embedding reference
    embedding_id: Optional[UUID] = None
    
    @abstractmethod
    def load_from_path(self, path: str) -> None:
        """Nature-specific loading logic."""
        ...
    
    @abstractmethod
    def compute_hash(self) -> str:
        """Compute content hash (SHA256 or nature-specific)."""
        ...
    
    @abstractmethod
    def detect_type(self) -> FileType:
        """Detect the content's file type."""
        ...
    
    @abstractmethod
    def get_preview(self, max_lines: int = 10) -> str:
        """Generate a preview appropriate to this content's nature."""
        ...
    
    @abstractmethod
    def validate(self) -> bool:
        """Validate content integrity for this nature."""
        ...
    
    def get_metadata(self) -> dict[str, Any]:
        """Return nature-specific metadata (overridable)."""
        return {
            "size": self.content_size,
            "hash": self.content_hash,
            "mime_type": self.mime_type,
        }
```

## Concrete Implementations

### TextContent

For plain text files (`.txt`, `.log`, `.cfg`, `.ini`, ...).

```python
class TextContent(ContentBase):
    encoding: ContentEncoding = ContentEncoding.UTF8
    text_content: Optional[str] = None
    line_count: int = 0
    
    def load_from_path(self, path: str) -> None:
        self.raw_data = Path(path).read_bytes()
        self.text_content = self.raw_data.decode(self.encoding.value)
        self.line_count = self.text_content.count("\n") + 1
        self.content_size = len(self.raw_data)
    
    def compute_hash(self) -> str:
        return hashlib.sha256(self.raw_data or b"").hexdigest()
    
    def detect_type(self) -> FileType:
        return FileType.TEXT
    
    def get_preview(self, max_lines: int = 10) -> str:
        lines = (self.text_content or "").splitlines()[:max_lines]
        return "\n".join(lines)
    
    def validate(self) -> bool:
        try:
            (self.raw_data or b"").decode(self.encoding.value)
            return True
        except UnicodeDecodeError:
            return False
    
    def get_metadata(self) -> dict[str, Any]:
        meta = super().get_metadata()
        meta.update({
            "encoding": self.encoding.value,
            "line_count": self.line_count,
        })
        return meta
```

### CodeContent

For source code files (`.py`, `.js`, `.ts`, `.cpp`, `.java`, ...).

```python
class CodeContent(ContentBase):
    encoding: ContentEncoding = ContentEncoding.UTF8
    text_content: Optional[str] = None
    line_count: int = 0
    language: Optional[str] = None          # Detected language
    has_syntax_errors: bool = False
    imports: list[str] = []                 # Parsed imports/dependencies
    functions: list[str] = []               # Top-level functions/classes
    
    def load_from_path(self, path: str) -> None:
        self.raw_data = Path(path).read_bytes()
        self.text_content = self.raw_data.decode(self.encoding.value)
        self.language = self._detect_language(path)
        self.line_count = self.text_content.count("\n") + 1
        self.content_size = len(self.raw_data)
        self._parse_structure()
    
    def compute_hash(self) -> str:
        # Hash ignores whitespace-only changes for code
        normalized = re.sub(r"\s+", " ", (self.text_content or "")).strip().encode()
        return hashlib.sha256(normalized).hexdigest()
    
    def detect_type(self) -> FileType:
        return FileType.CODE
    
    def get_preview(self, max_lines: int = 10) -> str:
        lines = (self.text_content or "").splitlines()[:max_lines]
        return "\n".join(f"{i+1}: {l}" for i, l in enumerate(lines))
    
    def validate(self) -> bool:
        # Language-specific validation (e.g., AST parse for Python)
        ...
    
    def _detect_language(self, path: str) -> Optional[str]:
        ext = Path(path).suffix.lower()
        LANGUAGE_MAP = {".py": "python", ".js": "javascript", ".ts": "typescript", ...}
        return LANGUAGE_MAP.get(ext)
    
    def _parse_structure(self) -> None:
        """Parse imports, functions, classes based on language."""
        ...
    
    def get_metadata(self) -> dict[str, Any]:
        meta = super().get_metadata()
        meta.update({
            "encoding": self.encoding.value,
            "language": self.language,
            "line_count": self.line_count,
            "imports": self.imports,
            "functions": self.functions,
        })
        return meta
```

### MarkupContent

For markup files (`.html`, `.xml`, `.svg`, `.md`, `.yaml`, `.json`, ...).

```python
class MarkupContent(ContentBase):
    encoding: ContentEncoding = ContentEncoding.UTF8
    text_content: Optional[str] = None
    markup_type: Optional[str] = None        # html, xml, json, yaml, markdown
    is_well_formed: bool = True
    root_tag: Optional[str] = None
    
    def load_from_path(self, path: str) -> None:
        self.raw_data = Path(path).read_bytes()
        self.text_content = self.raw_data.decode(self.encoding.value)
        self.markup_type = self._detect_markup_type(path)
        self.content_size = len(self.raw_data)
        self._validate_structure()
    
    def compute_hash(self) -> str:
        return hashlib.sha256(self.raw_data or b"").hexdigest()
    
    def detect_type(self) -> FileType:
        return FileType.MARKUP
    
    def get_preview(self, max_lines: int = 10) -> str:
        lines = (self.text_content or "").splitlines()[:max_lines]
        return "\n".join(lines)
    
    def validate(self) -> bool:
        return self.is_well_formed
    
    def _detect_markup_type(self, path: str) -> Optional[str]:
        ext = Path(path).suffix.lower()
        MARKUP_MAP = {".html": "html", ".xml": "xml", ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".md": "markdown"}
        return MARKUP_MAP.get(ext)
    
    def _validate_structure(self) -> None:
        """Parse and validate based on markup type."""
        ...
```

### DataContent

For structured data files (`.csv`, `.tsv`, `.parquet`, `.db`, `.sqlite`, ...).

```python
class DataContent(ContentBase):
    data_format: Optional[str] = None        # csv, tsv, parquet, sqlite
    row_count: int = 0
    column_count: int = 0
    columns: list[str] = []
    schema: Optional[dict[str, str]] = None  # column → type mapping
    
    def load_from_path(self, path: str) -> None:
        self.raw_data = Path(path).read_bytes()
        self.data_format = self._detect_format(path)
        self.content_size = len(self.raw_data)
        self._analyze_schema()
    
    def compute_hash(self) -> str:
        return hashlib.sha256(self.raw_data or b"").hexdigest()
    
    def detect_type(self) -> FileType:
        return FileType.DATA
    
    def get_preview(self, max_lines: int = 10) -> str:
        # Return first N rows as formatted table
        ...
    
    def validate(self) -> bool:
        # Schema validation, structural integrity
        ...
```

### BinaryContent

For binary files (`.exe`, `.dll`, `.so`, `.bin`, `.dat`, compressed archives, ...).

```python
class BinaryContent(ContentBase):
    is_executable: bool = False
    magic_bytes: bytes = b""
    
    def load_from_path(self, path: str) -> None:
        self.raw_data = Path(path).read_bytes()
        self.content_size = len(self.raw_data)
        self.magic_bytes = self.raw_data[:8]
        self.is_executable = self._check_executable()
    
    def compute_hash(self) -> str:
        return hashlib.sha256(self.raw_data or b"").hexdigest()
    
    def detect_type(self) -> FileType:
        return FileType.BINARY
    
    def get_preview(self, max_lines: int = 10) -> str:
        # Hex dump preview
        data = self.raw_data or b""
        lines = []
        for i in range(0, min(len(data), 160), 16):
            chunk = data[i:i+16]
            hex_part = " ".join(f"{b:02x}" for b in chunk)
            ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{i:08x}  {hex_part:<48}  {ascii_part}")
        return "\n".join(lines)
    
    def validate(self) -> bool:
        return self.raw_data is not None and len(self.raw_data) > 0
    
    def _check_executable(self) -> bool:
        ELF = b"\x7fELF"
        PE = b"MZ"
        MACH_O = b"\xcf\xfa\xed\xfe"
        return (self.magic_bytes.startswith(PE) or 
                self.magic_bytes.startswith(ELF) or 
                self.magic_bytes.startswith(MACH_O))
```

### ImageContent

For image files (`.png`, `.jpg`, `.gif`, `.svg`, `.bmp`, ...).

```python
class ImageContent(ContentBase):
    width: int = 0
    height: int = 0
    color_mode: Optional[str] = None         # RGB, RGBA, grayscale, etc.
    has_alpha: bool = False
    
    def load_from_path(self, path: str) -> None:
        self.raw_data = Path(path).read_bytes()
        self.content_size = len(self.raw_data)
        self._extract_dimensions()
    
    def compute_hash(self) -> str:
        return hashlib.sha256(self.raw_data or b"").hexdigest()
    
    def detect_type(self) -> FileType:
        return FileType.IMAGE
    
    def get_preview(self, max_lines: int = 10) -> str:
        return f"[Image {self.width}x{self.height}, {self.color_mode}]"
    
    def validate(self) -> bool:
        return self.width > 0 and self.height > 0
    
    def _extract_dimensions(self) -> None:
        # Read dimensions from file header without full decode
        ...
```

## Content Factory

```python
class ContentFactory:
    """
    Factory that creates the appropriate Content subclass based on file type.
    """
    _registry: dict[FileType, type[ContentBase]] = {
        FileType.TEXT: TextContent,
        FileType.CODE: CodeContent,
        FileType.MARKUP: MarkupContent,
        FileType.DATA: DataContent,
        FileType.BINARY: BinaryContent,
        FileType.IMAGE: ImageContent,
    }
    
    @classmethod
    def register(cls, file_type: FileType, content_class: type[ContentBase]) -> None:
        """Register a custom content type."""
        cls._registry[file_type] = content_class
    
    @classmethod
    def create(cls, file_id: UUID, file_path: str) -> ContentBase:
        """Create the appropriate Content subclass for the given file."""
        file_type = cls._detect_file_type(file_path)
        content_class = cls._registry.get(file_type, BinaryContent)
        content = content_class(file_id=file_id)
        content.load_from_path(file_path)
        return content
    
    @classmethod
    def _detect_file_type(cls, file_path: str) -> FileType:
        ext = Path(file_path).suffix.lower()
        CODE_EXTS = {".py", ".js", ".ts", ".cpp", ".c", ".java", ".go", ".rs", ".rb"}
        TEXT_EXTS = {".txt", ".log", ".cfg", ".ini", ".env"}
        MARKUP_EXTS = {".html", ".xml", ".json", ".yaml", ".yml", ".md", ".svg"}
        DATA_EXTS = {".csv", ".tsv", ".parquet", ".db", ".sqlite"}
        IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp"}
        
        if ext in CODE_EXTS: return FileType.CODE
        if ext in TEXT_EXTS: return FileType.TEXT
        if ext in MARKUP_EXTS: return FileType.MARKUP
        if ext in DATA_EXTS: return FileType.DATA
        if ext in IMAGE_EXTS: return FileType.IMAGE
        return FileType.BINARY
```

## ContentNode (Updated with Content)

```python
class ContentNode(FileSystemNode):
    size: int = 0
    extension: str = ""
    modified_time: Optional[datetime] = None
    created_time: Optional[datetime] = None
    accessed_time: Optional[datetime] = None
    
    # Composed content component (lazy-loaded, polymorphic)
    content: Optional[ContentBase] = None
```

## Standalone Usage

Content classes are designed to work **independently** of the rest of the system:

```python
# Use in another project without FileSystemNode
content = CodeContent(file_id=uuid4())
content.load_from_path("/path/to/script.py")
print(content.get_preview())
print(content.imports)
print(content.functions)

# Serialize / deserialize
json_str = content.model_dump_json()
restored = CodeContent.model_validate_json(json_str)
```

## Content vs Context - Distinction

**Content** = File data (raw bytes, text, encoding, hash, nature-specific metadata) → managed by `Content*` entities
**Context** = Semantic grouping (participants, relations, scope) → managed by `Context` entity

These are completely separate concepts:
- Content is about **what** a file contains and **how** to handle it
- Context is about **why** files are grouped together semantically
