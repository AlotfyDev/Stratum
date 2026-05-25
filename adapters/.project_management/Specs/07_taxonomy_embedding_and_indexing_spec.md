# Taxonomy Embedding and Indexing — Design Spec

## Scope

This spec covers Stage 2 (`EmbedStage`) and Stage 4 (`VectorIndexStage`) of `TaxonomyIngestionPipeline`. Both are **reused** from `pipeline.py` — no new code. This document explains how they work with taxonomy items and documents the separate FAISS index.

## Stage 2: EmbedStage (Reuse)

### Class

```python
class _EmbedStage(Stage):
    def __init__(self, embedder: EmbeddingAdapter) -> None:
        super().__init__("embed", [_EmbedUnit(embedder)])
```

`_EmbedUnit` reads `context["items"]`, extracts `item["text"]` from each item, calls `embedder.embed(texts)`, and stores the result in `context["embeddings"]`.

### Text Field Assembly

For taxonomy items, the `"text"` field is assembled as:

```python
item["text"] = f"{node.name}: {node.description}"
```

This produces embedding inputs like:
- `"File: A named resource that stores data persistently"`
- `"Pipe: A unidirectional data channel between processes"`

### EmbeddingAdapter

- **Concrete class:** `ONNXEmbeddingAdapter`
- **Model:** `e5-small-v2` (384-dim)
- **Output:** Normalized embeddings (L2)
- **Batch size:** Configurable (default 32)

### Batch Strategy

With a default batch size of 32, N taxonomy nodes are processed in ceil(N/32) batches. For a taxonomy with N=158:

| Batch | Item Range | Size | Output Shape |
|-------|-----------|------|-------------|
| 1 | 0–31 | 32 | (32, 384) |
| 2 | 32–63 | 32 | (32, 384) |
| 3 | 64–95 | 32 | (32, 384) |
| 4 | 96–127 | 32 | (32, 384) |
| 5 | 128–157 | 30 | (30, 384) |

Final tensor: `(158, 384)`, float32.

### No Changes Required

`_EmbedStage` operates generically on `context["items"]`. Taxonomy items and document items are indistinguishable at this stage — both have a `"text"` key. No taxonomy-specific logic needed.

## Stage 4: VectorIndexStage (Reuse)

### Class

```python
class _VectorIndexStage(Stage):
    def __init__(self, vector_index: VectorIndexAdapter) -> None:
        super().__init__("vector_index", [_VectorIndexUnit(vector_index)])
```

`_VectorIndexUnit` reads `context["embeddings"]` and `context["items"]`, extracts IDs from items, calls `vector_index.add(embeddings, ids)`.

### ID Extraction

IDs come from `context["items"][i]["id"]` (the sequential int assigned during node insert):

```python
ids = np.array([item["id"] for item in context["items"]], dtype=np.int64)
vector_index.add(embeddings, ids)
```

## Separate FAISS Index Specification

`TaxonomyIngestionPipeline` MUST receive its own `VectorIndexAdapter` instance — NOT shared with `IngestionPipeline`.

| Property | Value |
|----------|-------|
| Index type | `IndexFlatIP` (inner product) |
| ID wrapper | `IndexIDMap` for `INT64` ID mapping |
| Dimension | 384 (e5-small-v2) |
| Metric | Inner Product (cosine on normalized vectors) |
| Storage | Separate `.faiss` file from document index |
| Name label | `"taxonomy_index"` |

### Creation Example

```python
taxonomy_vector_index = FaissVectorIndexAdapter(
    dimension=384,
    index_type="flat_ip",
    index_path="./data/taxonomy_index.faiss",
)
```

### ID Range Notes

Taxonomy IDs are sequential `INT64` starting from 1 (e.g., 1–158). Document IDs are `sha256` → `int64` hashes. Both are `INT64` but live in **separate indices** so there is no collision risk.

### No Changes Required

`_VectorIndexStage` operates generically on `context["items"]` and `context["embeddings"]`. No taxonomy-specific changes.

## Edge Cases

### Empty Items
- `embeddings` is `(0, 384)` — `embedder.embed([])` returns empty array
- `vector_index.add(empty_array, empty_array)` is a no-op per FAISS
- `vector_index.size` returns `0`

### Single Node
- Batch of 1: `embeddings` is `(1, 384)`
- FAISS index has single entry after add
- Search returns this single entry for any query

### Embedding Failure
- If `ONNXEmbeddingAdapter.embed()` raises (OOM, model load failure), exception propagates
- No recovery — pipeline must be retried
