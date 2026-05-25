# Semantic Discovery Pipeline

Discovers and creates semantic relations between nodes.

## Pipeline Definition

```
parse_imports → resolve_import_targets → create_import_relations
→ compute_similarity → create_similarity_relations
→ detect_dependency_clusters → auto_create_contexts → prune_orphan_relations
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `ParseImports` | Parse import statements from code files | `code_nodes` | `imports: list[ImportInfo]` |
| `ResolveImportTargets` | Map imports to actual ContentNodes | `imports`, `registry` | `resolved: list[ImportPair]` |
| `CreateImportRelations` | Create IMPORTS relations from resolved imports | `resolved` | — |
| `ComputeSimilarity` | Find similar files via embeddings | `embeddings`, `threshold` | `similar_pairs: list[UUID, UUID]` |
| `CreateSimilarityRelations` | Create SIMILAR_TO relations | `similar_pairs` | — |
| `DetectDependencyClusters` | Find clusters of mutually dependent files | `relations` | `clusters: list[list[UUID]]` |
| `AutoCreateContexts` | Create AUTO_DISCOVERED contexts from clusters | `clusters` | `contexts: list[Context]` |
| `PruneOrphanRelations` | Remove relations referencing deleted nodes | `registry` | — |

## Pipeline Implementation

```python
class SemanticDiscoveryPipeline(Pipeline):
    """
    Pipeline: registry → parse → resolve → discover → create relations → create contexts
    """
    
    def build_stages(self,
                     import_parser: Stage,
                     similarity_computer: Stage,
                     cluster_detector: Stage,
                     **kwargs) -> list[Stage]:
        
        return [
            import_parser,             # Injected: PythonImportParser / JSImportParser / MultiLangParser
            ResolveImportTargets(),
            CreateImportRelations(),
            similarity_computer,       # Injected: EmbeddingSimilarityComputer
            CreateSimilarityRelations(),
            cluster_detector,          # Injected: DependencyClusterDetector / GraphClusterDetector
            AutoCreateContexts(),
            PruneOrphanRelations(),
        ]
```

## Injected Processing Units

| Stage | Units |
|-------|-------|
| ParseImports | `PythonImportParser`, `JSImportParser`, `MultiLangImportParser` |
| ComputeSimilarity | `EmbeddingSimilarityComputer` |
| DetectDependencyClusters | `DependencyClusterDetector`, `GraphClusterDetector` |

## Discovery Strategies

### Import-Based Discovery
- Parse import/require/include statements from code files
- Resolve import paths to actual ContentNodes in registry
- Create `IMPORTS` semantic relations between source and target

### Similarity-Based Discovery
- Use embedding vectors to find content-similar files
- Apply similarity threshold (e.g., cosine > 0.8)
- Create `SIMILAR_TO` relations with confidence score

### Cluster-Based Context Discovery
- Analyze relation graph for densely connected subgraphs
- Group nodes into dependency clusters
- Auto-create `Context` entities with `AUTO_DISCOVERED` scope

### Orphan Cleanup
- Scan all relations for references to DELETED nodes
- Remove orphan relations
- Update context participant lists

## Data Flow

```
StageContext.data accumulation:
  1. ParseImports → {"imports": [ImportInfo(...), ...]}
  2. ResolveImportTargets → {..., "resolved": [ImportPair(source_id, target_id), ...]}
  3. CreateImportRelations → (creates IMPORTS relations in SemanticRelationRegistry)
  4. ComputeSimilarity → {..., "similar_pairs": [(UUID, UUID, score), ...]}
  5. CreateSimilarityRelations → (creates SIMILAR_TO relations)
  6. DetectDependencyClusters → {..., "clusters": [[UUID, ...], ...]}
  7. AutoCreateContexts → (creates Context entities in ContextRegistry)
  8. PruneOrphanRelations → (removes invalid relations)
```
