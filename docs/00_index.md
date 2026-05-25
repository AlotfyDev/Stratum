# Stratum — Documentation Index

## System Entities

| # | File | Topic | Status |
|---|------|-------|--------|
| 01 | [System_Entities/01_overview.md](System_Entities/01_overview.md) | Overview and Core Concepts | Done |
| 02 | [System_Entities/02_data_structures_enums.md](System_Entities/02_data_structures_enums.md) | Enums and VersionedMixin | Done |
| 03 | [System_Entities/03_layer_entity.md](System_Entities/03_layer_entity.md) | Layer Entity | Done |
| 04 | [System_Entities/04_node_types.md](System_Entities/04_node_types.md) | Node Types (FileSystemNode, ContentNode, FolderNode, StartingPointNode) | Done |
| 05 | [System_Entities/05_semantic_relations.md](System_Entities/05_semantic_relations.md) | Semantic Relations System | Done |
| 06 | [System_Entities/06_content_component.md](System_Entities/06_content_component.md) | Content Component (Polymorphic) | Done |
| 07 | [System_Entities/07_registry.md](System_Entities/07_registry.md) | FileSystemRegistry | Done |
| 08 | [System_Entities/08_context_system.md](System_Entities/08_context_system.md) | Context System | Done |
| 09 | [System_Entities/09_embeddings.md](System_Entities/09_embeddings.md) | Embeddings Model | Done |
| 20 | [System_Entities/20_path_entity.md](System_Entities/20_path_entity.md) | Path Entity | Done |

## System Layers

| # | File | Topic | Status |
|---|------|-------|--------|
| 10 | [System_Layers/10_persistence_layer.md](System_Layers/10_persistence_layer.md) | Persistence Layer (Adapters) | Done |
| 11 | [System_Layers/11_cache_layer.md](System_Layers/11_cache_layer.md) | Cache/Memory Layer (Adapters) | Done |
| 14 | [System_Layers/14_presentation_layer.md](System_Layers/14_presentation_layer.md) | Presentation Domain | Done |
| 15 | [System_Layers/15_artifacts_export.md](System_Layers/15_artifacts_export.md) | Artifacts & Export Schemas | Done |

## System Domain By Layer

| # | File | Topic | Status |
|---|------|-------|--------|
| 12 | [System_Domain_By_Layer/12_path_handling.md](System_Domain_By_Layer/12_path_handling.md) | Cross-Platform Path Handling | Done |
| 13 | [System_Domain_By_Layer/13_insights_analytics.md](System_Domain_By_Layer/13_insights_analytics.md) | Insights & Analytics | Done |
| 15 | [15_cache_model.md](15_cache_model.md) | Cache Model Overview | Done |
| 16 | [System_Domain_By_Layer/16_configuration.md](System_Domain_By_Layer/16_configuration.md) | Configuration | Done |
| 17 | [17_error_handling.md](17_error_handling.md) | Error Handling Overview | Done |
| 18 | [18_concurrency_model.md](18_concurrency_model.md) | Concurrency Model | Done |
| 19 | [System_Domain_By_Layer/19_architecture_decisions.md](System_Domain_By_Layer/19_architecture_decisions.md) | Architecture Decisions | Done |
| 21 | [System_Domain_By_Layer/21_abstract_template_pattern.md](System_Domain_By_Layer/21_abstract_template_pattern.md) | Abstract / Template Pattern | Done |

## Operational Pipelines

| File | Pipeline | Description | Status |
|------|----------|-------------|--------|
| [Operational_Pipelines/pipeline_core_concepts.md](Operational_Pipelines/pipeline_core_concepts.md) | Core Concepts | Stage, Pipeline, Registry, Processing Units, Composition | Done |
| [Operational_Pipelines/pipeline_scan.md](Operational_Pipelines/pipeline_scan.md) | Scan | path -> FileSystemRegistry | Done |
| [Operational_Pipelines/pipeline_diff.md](Operational_Pipelines/pipeline_diff.md) | Diff | persisted_state + current_fs -> diff_result -> updated_registry | Done |
| [Operational_Pipelines/pipeline_query.md](Operational_Pipelines/pipeline_query.md) | Query | raw_query -> cache_check -> resolve -> fetch -> transform -> format | Done |
| [Operational_Pipelines/pipeline_mutation.md](Operational_Pipelines/pipeline_mutation.md) | Mutation | mutation_request -> validate -> execute -> cascade -> persist | Done |
| [Operational_Pipelines/pipeline_embedding.md](Operational_Pipelines/pipeline_embedding.md) | Embedding | content_nodes -> filter -> extract -> encode -> register -> index | Done |
| [Operational_Pipelines/pipeline_semantic_discovery.md](Operational_Pipelines/pipeline_semantic_discovery.md) | Semantic Discovery | registry -> parse -> resolve -> discover -> relations -> contexts | Done |
| [Operational_Pipelines/pipeline_persistence_sync.md](Operational_Pipelines/pipeline_persistence_sync.md) | Persistence Sync | registry -> detect_dirty -> batch -> write -> verify -> checkpoint | Done |
| [Operational_Pipelines/pipeline_export.md](Operational_Pipelines/pipeline_export.md) | Export | registry -> snapshot -> serialize -> write -> register | Done |

## Error Handling & Recovery

| File | Topic | Status |
|------|-------|--------|
| [Error_Handling_Recovery/00_overview.md](Error_Handling_Recovery/00_overview.md) | Overview | Done |
| [Error_Handling_Recovery/01_error_taxonomy.md](Error_Handling_Recovery/01_error_taxonomy.md) | Error Taxonomy | Done |
| [Error_Handling_Recovery/02_error_registry.md](Error_Handling_Recovery/02_error_registry.md) | Error Registry | Done |
| [Error_Handling_Recovery/03_recovery_policy.md](Error_Handling_Recovery/03_recovery_policy.md) | Recovery Policy | Done |
| [Error_Handling_Recovery/04_recovery_strategy_abstract.md](Error_Handling_Recovery/04_recovery_strategy_abstract.md) | Abstract Recovery Strategy | Done |
| [Error_Handling_Recovery/05_concrete_strategies.md](Error_Handling_Recovery/05_concrete_strategies.md) | Concrete Strategies | Done |
| [Error_Handling_Recovery/06_recovery_pipeline.md](Error_Handling_Recovery/06_recovery_pipeline.md) | Recovery Pipeline | Done |
| [Error_Handling_Recovery/07_state_recovery.md](Error_Handling_Recovery/07_state_recovery.md) | State Recovery | Done |
| [Error_Handling_Recovery/08_edge_case_handlers.md](Error_Handling_Recovery/08_edge_case_handlers.md) | Edge Case Handlers | Done |
| [Error_Handling_Recovery/09_standalone_usage.md](Error_Handling_Recovery/09_standalone_usage.md) | Standalone Usage | Done |

## Areas Still To Be Documented

| Area | Status |
|------|--------|
| Ownership Modeling | TBD |
| System Architecture Dependency Model | TBD |
| Observability & Monitoring | TBD |
| Performance & Scaling | TBD |
| Use Cases & User Journeys | TBD |
| Testing Strategy | TBD |
| Security Model | TBD |
| Versioning & Migration | TBD |
| Configuration Management | TBD |
| Event & Notification System | TBD |
