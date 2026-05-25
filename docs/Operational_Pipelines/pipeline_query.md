# Query Pipeline

Handles user queries against the registry with caching.

## Pipeline Definition

```
parse_query → check_cache → resolve_targets → fetch_data → transform_data
→ [compute_metrics] → format_output → [store_cache]
```

## Stage Contracts

| Stage | Contract | Input | Output |
|-------|----------|-------|--------|
| `ParseQuery` | Parse and validate query input | `raw_input` | `query: ParsedQuery` |
| `CheckCache` | Check if result is cached | `query` | `cached_result` or None |
| `ResolveTargets` | Resolve query to target node IDs | `query`, `registry` | `target_ids: list[UUID]` |
| `FetchData` | Fetch node/relation/context data | `target_ids`, `registry` | `raw_data` |
| `TransformData` | Apply filtering, sorting, projection | `raw_data`, `query` | `transformed_data` |
| `ComputeMetrics` (optional) | Compute analytics on result set | `transformed_data` | `metrics` |
| `FormatOutput` | Format for presentation (json/table/markdown) | `transformed_data`, `format` | `formatted_output` |
| `StoreCache` (optional) | Cache result for future queries | `query`, `formatted_output` | — |

## Pipeline Implementation

```python
class QueryPipeline(Pipeline):
    """
    Pipeline: raw_query → cache_check → resolve → fetch → transform → format
    """
    
    def build_stages(self,
                     query_parser: Stage,
                     data_fetcher: Stage,
                     output_formatter: Stage,
                     cache_processor: Optional[Stage] = None,
                     metrics_processor: Optional[Stage] = None,
                     **kwargs) -> list[Stage]:
        
        stages: list[Stage] = [
            query_parser,              # Injected: LayerQueryParser / NodeQueryParser / ContextQueryParser
            cache_processor or CacheCheck(),
            ResolveTargets(),
            data_fetcher,              # Injected: NodeFetcher / RelationFetcher / ContextFetcher
        ]
        
        stages.append(TransformData())
        
        if metrics_processor:
            stages.append(metrics_processor)  # Injected: StatsMetrics / GraphMetrics
        
        stages.append(output_formatter)       # Injected: JsonFormatter / TableFormatter / MarkdownFormatter
        
        if cache_processor:
            stages.append(StoreCache())
        
        return stages
```

## Injected Processing Units

| Stage | Units |
|-------|-------|
| ParseQuery | `LayerQueryParser`, `NodeQueryParser`, `ContextQueryParser`, `RelationQueryParser` |
| FetchData | `NodeDataFetcher`, `RelationDataFetcher`, `ContextDataFetcher` |
| FormatOutput | `JsonOutputFormatter`, `TableOutputFormatter`, `MarkdownOutputFormatter` |
| ComputeMetrics | `StatsMetrics`, `GraphMetrics` |

## Data Flow

```
StageContext.data accumulation:
  1. ParseQuery → {"query": ParsedQuery(...)}
  2. CheckCache → {"cache_hit": True/False, "cached_result": ... or None}
  3. ResolveTargets → {..., "target_ids": [UUID, ...]}
  4. FetchData → {..., "raw_data": [node/relation objects]}
  5. TransformData → {..., "transformed_data": filtered/sorted/projected}
  6. ComputeMetrics → {..., "metrics": {...}}
  7. FormatOutput → {..., "formatted_output": str/dict}
  8. StoreCache → (caches the result)
```
