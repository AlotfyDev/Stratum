# Stratum — Architecture Specification

## System Entities

| # | File | Topic |
|---|------|-------|
| 01 | [System_Entities/01_overview.md](System_Entities/01_overview.md) | Overview and Core Concepts |
| 02 | [System_Entities/02_data_structures_enums.md](System_Entities/02_data_structures_enums.md) | Enums and VersionedMixin |
| 03 | [System_Entities/03_layer_entity.md](System_Entities/03_layer_entity.md) | Layer Entity |
| 04 | [System_Entities/04_node_types.md](System_Entities/04_node_types.md) | Node Types (FileSystemNode, ContentNode, FolderNode, StartingPointNode) |
| 05 | [System_Entities/05_semantic_relations.md](System_Entities/05_semantic_relations.md) | Semantic Relations System |
| 06 | [System_Entities/06_content_component.md](System_Entities/06_content_component.md) | Content Component (Polymorphic) |
| 07 | [System_Entities/07_registry.md](System_Entities/07_registry.md) | FileSystemRegistry |
| 08 | [System_Entities/08_context_system.md](System_Entities/08_context_system.md) | Context System |
| 09 | [System_Entities/09_embeddings.md](System_Entities/09_embeddings.md) | Embeddings Model |
| 20 | [System_Entities/20_path_entity.md](System_Entities/20_path_entity.md) | Path Entity |

## System Layers

| # | File | Topic |
|---|------|-------|
| 10 | [System_Layers/10_persistence_layer.md](System_Layers/10_persistence_layer.md) | Persistence Layer (Adapters) |
| 11 | [System_Layers/11_cache_layer.md](System_Layers/11_cache_layer.md) | Cache/Memory Layer (Adapters) |
| 14 | [System_Layers/14_presentation_layer.md](System_Layers/14_presentation_layer.md) | Presentation Domain |
| 15 | [System_Layers/15_artifacts_export.md](System_Layers/15_artifacts_export.md) | Artifacts & Export Schemas |

## System Domain By Layer

| # | File | Topic |
|---|------|-------|
| 12 | [System_Domain_By_Layer/12_path_handling.md](System_Domain_By_Layer/12_path_handling.md) | Cross-Platform Path Handling |
| 13 | [System_Domain_By_Layer/13_insights_analytics.md](System_Domain_By_Layer/13_insights_analytics.md) | Insights & Analytics |
| 16 | [System_Domain_By_Layer/16_configuration.md](System_Domain_By_Layer/16_configuration.md) | Configuration |
| 17 | [System_Domain_By_Layer/17_module_structure.md](System_Domain_By_Layer/17_module_structure.md) | Module Structure |
| 18 | [System_Domain_By_Layer/18_state_machine.md](System_Domain_By_Layer/18_state_machine.md) | State Machine Flow |
| 19 | [System_Domain_By_Layer/19_architecture_decisions.md](System_Domain_By_Layer/19_architecture_decisions.md) | Architecture Decisions |
| 21 | [System_Domain_By_Layer/21_abstract_template_pattern.md](System_Domain_By_Layer/21_abstract_template_pattern.md) | Abstract / Template Pattern |

## Cross-Cutting Topics

| # | File | Topic |
|---|------|-------|
| 15 | [15_cache_model.md](15_cache_model.md) | Cache Model Overview |
| 17 | [17_error_handling.md](17_error_handling.md) | Error Handling Overview |
| 18 | [18_concurrency_model.md](18_concurrency_model.md) | Concurrency Model |

## Operational Pipelines

| File | Pipeline | Description |
|------|----------|-------------|
| [Operational_Pipelines/pipeline_core_concepts.md](Operational_Pipelines/pipeline_core_concepts.md) | Core Concepts | Stage, Pipeline, Registry, Processing Units, Composition |
| [Operational_Pipelines/pipeline_scan.md](Operational_Pipelines/pipeline_scan.md) | Scan | path → FileSystemRegistry |
| [Operational_Pipelines/pipeline_diff.md](Operational_Pipelines/pipeline_diff.md) | Diff | persisted_state + current_fs → diff_result → updated_registry |
| [Operational_Pipelines/pipeline_query.md](Operational_Pipelines/pipeline_query.md) | Query | raw_query → cache_check → resolve → fetch → transform → format |
| [Operational_Pipelines/pipeline_mutation.md](Operational_Pipelines/pipeline_mutation.md) | Mutation | mutation_request → validate → execute → cascade → persist |
| [Operational_Pipelines/pipeline_embedding.md](Operational_Pipelines/pipeline_embedding.md) | Embedding | content_nodes → filter → extract → encode → register → index |
| [Operational_Pipelines/pipeline_semantic_discovery.md](Operational_Pipelines/pipeline_semantic_discovery.md) | Semantic Discovery | registry → parse → resolve → discover → relations → contexts |
| [Operational_Pipelines/pipeline_persistence_sync.md](Operational_Pipelines/pipeline_persistence_sync.md) | Persistence Sync | registry → detect_dirty → batch → write → verify → checkpoint |
| [Operational_Pipelines/pipeline_export.md](Operational_Pipelines/pipeline_export.md) | Export | registry → snapshot → serialize → write → register |

## Ownership Modeling

| File | Topic |
|------|-------|
| Ownership_Modeling/ | _TBD_ |

## System Architecture Dependency Model

| File | Topic |
|------|-------|
| System_Architecture_Dependency_Model/ | _TBD_ |

## Error Handling & Recovery

| File | Topic |
|------|-------|
| [Error_Handling_Recovery/00_overview.md](Error_Handling_Recovery/00_overview.md) | Overview |
| [Error_Handling_Recovery/01_error_taxonomy.md](Error_Handling_Recovery/01_error_taxonomy.md) | Error Taxonomy |
| [Error_Handling_Recovery/02_error_registry.md](Error_Handling_Recovery/02_error_registry.md) | Error Registry |
| [Error_Handling_Recovery/03_recovery_policy.md](Error_Handling_Recovery/03_recovery_policy.md) | Recovery Policy |
| [Error_Handling_Recovery/04_recovery_strategy_abstract.md](Error_Handling_Recovery/04_recovery_strategy_abstract.md) | Abstract Recovery Strategy |
| [Error_Handling_Recovery/05_concrete_strategies.md](Error_Handling_Recovery/05_concrete_strategies.md) | Concrete Strategies |
| [Error_Handling_Recovery/06_recovery_pipeline.md](Error_Handling_Recovery/06_recovery_pipeline.md) | Recovery Pipeline |
| [Error_Handling_Recovery/07_state_recovery.md](Error_Handling_Recovery/07_state_recovery.md) | State Recovery |
| [Error_Handling_Recovery/08_edge_case_handlers.md](Error_Handling_Recovery/08_edge_case_handlers.md) | Edge Case Handlers |
| [Error_Handling_Recovery/09_standalone_usage.md](Error_Handling_Recovery/09_standalone_usage.md) | Standalone Usage |
| [17_error_handling.md](17_error_handling.md) | Overview (implementation-focused) |

## Concurrency Model

| File | Topic |
|------|-------|
| [18_concurrency_model.md](18_concurrency_model.md) | Concurrency Model |

## Observability & Monitoring

| File | Topic |
|------|-------|
| Observability_Monitoring/ | _TBD_ |

## Performance & Scaling

| File | Topic |
|------|-------|
| Performance_Scaling/ | _TBD_ |

## Use Cases & User Journeys

| File | Topic |
|------|-------|
| Use_Cases_UserJourneys/ | _TBD_ |

## Testing Strategy

| File | Topic |
|------|-------|
| Testing_Strategy/ | _TBD_ |

## Security Model

| File | Topic |
|------|-------|
| Security_Model/ | _TBD_ |

## Versioning & Migration

| File | Topic |
|------|-------|
| Versioning_Migration/ | _TBD_ |

## Configuration Management

| File | Topic |
|------|-------|
| Configuration_Management/ | _TBD_ |

## Event & Notification System

| File | Topic |
|------|-------|
| Event_Notification_System/ | _TBD_ |
