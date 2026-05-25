# Embedding Pipeline

Generates and manages vector embeddings for file content.

## Pipeline Definition

```
filter_embeddable → extract_text → compute_hashes → check_cache
→ batch_encode → register_embeddings → update_similarity_index → cache_embeddings
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `FilterEmbeddableFiles` | Select files suitable for embedding | `content_nodes` | `embeddable: list[ContentNode]` |
| `ExtractTextContent` | Extract text from files | `embeddable` | `texts: dict[UUID, str]` |
| `ComputeContentHashes` | Hash content for cache lookup | `texts` | `hashes: dict[UUID, str]` |
| `CheckEmbeddingCache` | Check cache for existing embeddings | `hashes`, `model` | `cached: dict[UUID, Embedding]`, `miss_ids: list[UUID]` |
| `BatchEncode` | Generate embeddings for cache misses | `miss_ids`, `texts`, `model` | `new_embeddings: dict[UUID, Embedding]` |
| `RegisterEmbeddings` | Add embeddings to registry | `new_embeddings` | — |
| `UpdateSimilarityIndex` | Update similarity indices | `all_embeddings` | — |
| `CacheEmbeddings` | Store in cache | `all_embeddings` | — |

## Pipeline Implementation

```python
class EmbeddingPipeline(Pipeline):
    """
    Pipeline: content_nodes → filter → extract → encode → register → index
    """
    
    def build_stages(self,
                     encoder: Stage,
                     **kwargs) -> list[Stage]:
        
        return [
            FilterEmbeddableFiles(),
            ExtractTextContent(),
            ComputeContentHashes(),
            CheckEmbeddingCache(),
            encoder,                   # Injected: MiniLMEncoder / OpenAIEmbedder / MockEncoder
            RegisterEmbeddings(),
            UpdateSimilarityIndex(),
            CacheEmbeddings(),
        ]
```

## Injected Processing Units

| Stage | Units |
|-------|-------|
| BatchEncode | `MiniLMEncoder`, `OpenAIEmbedder`, `MockEncoder` |

## Filtering Rules

- **Include**: text files, code files, markup files
- **Exclude**: binary files, images, archives, files > size threshold
- **Skip**: files without content loaded (lazy loading case)

## Data Flow

```
StageContext.data accumulation:
   1. FilterEmbeddableFiles → {"embeddable": [ContentNode(...), ...]}
  2. ExtractTextContent → {..., "texts": {UUID: "content text", ...}}
  3. ComputeContentHashes → {..., "hashes": {UUID: "sha256...", ...}}
  4. CheckEmbeddingCache → {..., "cached": {UUID: Embedding}, "miss_ids": [UUID, ...]}
  5. BatchEncode → {..., "new_embeddings": {UUID: Embedding(...), ...}}
  6. RegisterEmbeddings → (adds to EmbeddingRegistry)
  7. UpdateSimilarityIndex → (updates similarity indices)
  8. CacheEmbeddings → (stores in embedding cache)
```
