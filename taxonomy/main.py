"""
Stratum — Main Architectural Taxonomy Graph
============================================

Builds the complete taxonomy graph from all documented architecture elements.
This is the SINGLE SOURCE OF TRUTH for coverage validation and impact analysis.
"""

from .core import (
    TaxonomyGraph, TaxonomyNode, TaxonomyEdge, TaxonomySubGraph,
    DomainType, NodeType, RelationType, Status,
)


def build_main_taxonomy() -> TaxonomyGraph:
    g = TaxonomyGraph(name="Stratum")

    # ══════════════════════════════════════════
    # DOMAIN: ENUMS (foundation)
    # ══════════════════════════════════════════

    enums_domain = g.add_node(TaxonomyNode(
        name="Enums",
        node_type=NodeType.CONCEPT,
        domain=DomainType.ENUM,
        description="All enumeration types across the system",
        source_file="System_Entities/02_data_structures_enums.md",
        status=Status.DOCUMENTED,
    ))

    for name, desc, file, status in [
        ("NodeState", "Lifecycle states", "System_Entities/02_data_structures_enums.md", Status.DOCUMENTED),
        ("OSPlatform", "Operating system platforms", "System_Entities/02_data_structures_enums.md", Status.DOCUMENTED),
        ("SemanticRelationType", "8 relation types", "System_Entities/05_semantic_relations.md", Status.DOCUMENTED),
        ("RelationDirection", "OUTBOUND/INBOUND/BIDIRECTIONAL", "System_Entities/05_semantic_relations.md", Status.DOCUMENTED),
        ("ContentEncoding", "UTF8/ASCII/LATIN1/BINARY/BASE64", "System_Entities/06_content_component.md", Status.DOCUMENTED),
        ("FileType", "TEXT/CODE/BINARY/MARKUP/DATA/IMAGE", "System_Entities/06_content_component.md", Status.DOCUMENTED),
        ("ContextScope", "USER_DEFINED/AUTO_DISCOVERED/PROJECT/FEATURE/TEMPORARY", "System_Entities/08_context_system.md", Status.DOCUMENTED),
        ("EmbeddingModel", "text-embedding models", "System_Entities/09_embeddings.md", Status.DOCUMENTED),
        ("SimilarityMetric", "COSINE/EUCLIDEAN/DOT_PRODUCT/MANHATTAN", "System_Entities/09_embeddings.md", Status.DOCUMENTED),
        ("CacheInvalidationPolicy", "ON_WRITE/TTL_BASED/LRU/CONTENT_HASH/VERSION_BASED", "System_Layers/11_cache_layer.md", Status.DOCUMENTED),
        ("ExportFormat", "JSON/GRAPHML/CSV/MARKDOWN/PLANTUML", "System_Layers/15_artifacts_export.md", Status.DOCUMENTED),
        ("PipelineStatus", "RUNNING/COMPLETED/FAILED/SKIPPED/PAUSED", "Operational_Pipelines/pipeline_core_concepts.md", Status.DOCUMENTED),
        ("StageOutcome", "CONTINUE/SKIP/ABORT/REPEAT", "Operational_Pipelines/pipeline_core_concepts.md", Status.DOCUMENTED),
    ]:
        node = g.add_node(TaxonomyNode(
            name=name,
            node_type=NodeType.ENUM,
            domain=DomainType.ENUM,
            description=desc,
            source_file=file,
            parent_id=enums_domain.id,
            status=status,
        ))

    # ══════════════════════════════════════════
    # DOMAIN: ENTITIES
    # ══════════════════════════════════════════

    entities_domain = g.add_node(TaxonomyNode(
        name="Entities",
        node_type=NodeType.CONCEPT,
        domain=DomainType.ENTITY,
        description="All domain entities",
        source_file="System_Entities/",
        status=Status.DOCUMENTED,
    ))

    # ── Mixins ──

    mixins = g.add_node(TaxonomyNode(
        name="Mixins",
        node_type=NodeType.MIXIN,
        domain=DomainType.ENTITY,
        source_file="System_Entities/02_data_structures_enums.md",
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
        properties=["version", "state", "last_modified"],
        methods=["bump_version", "mark_state"],
    ))

    versioned_mixin = g.add_node(TaxonomyNode(
        name="VersionedMixin",
        node_type=NodeType.MIXIN,
        domain=DomainType.ENTITY,
        source_file="System_Entities/02_data_structures_enums.md",
        parent_id=mixins.id,
        status=Status.DOCUMENTED,
        properties=["version", "state", "last_modified"],
        methods=["bump_version", "mark_state"],
    ))

    # ── Path (Primary Node Type — first class) ──
    path_node = g.add_node(TaxonomyNode(
        name="Path",
        node_type=NodeType.PATH,
        domain=DomainType.ENTITY,
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
        description="Primary path node — base for AbsolutePath and RelativePath",
    ))

    absolute_path = g.add_node(TaxonomyNode(
        name="AbsolutePath",
        node_type=NodeType.PATH,
        domain=DomainType.ENTITY,
        source_file="System_Entities/20_path_entity.md",
        parent_id=path_node.id,
        status=Status.DOCUMENTED,
        properties=["path_string", "path_hash", "depth", "extension"],
        description="Rooted absolute path (e.g. /home/user/file.md or C:\\Users\\...). Mandatory for every other node.",
    ))
    g.add_relation(absolute_path.id, path_node.id, RelationType.INHERITS)
    g.add_relation(absolute_path.id, versioned_mixin.id, RelationType.INHERITS)

    relative_path = g.add_node(TaxonomyNode(
        name="RelativePath",
        node_type=NodeType.PATH,
        domain=DomainType.ENTITY,
        parent_id=path_node.id,
        status=Status.DOCUMENTED,
        properties=["path_string", "context_name", "starting_point"],
        description="Contextual relative path — multiple instances allowed, depends on AbsolutePath.",
    ))
    g.add_relation(relative_path.id, path_node.id, RelationType.INHERITS)

    # ── Core Nodes ──

    core_nodes = g.add_node(TaxonomyNode(
        name="CoreNodes",
        node_type=NodeType.CONCEPT,
        domain=DomainType.ENTITY,
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
    ))

    fs_node = g.add_node(TaxonomyNode(
        name="FileSystemNode",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/04_node_types.md",
        parent_id=core_nodes.id,
        status=Status.DOCUMENTED,
        properties=["id", "name", "depth", "parent_id", "children_ids", "sibling_ids", "semantic_relations"],
        methods=["get_relative_path", "relative_to", "cross_platform_path", "get_parent_chain", "compute_relative_between"],
    ))
    g.add_relation(fs_node.id, versioned_mixin.id, RelationType.INHERITS)
    g.add_relation(fs_node.id, absolute_path.id, RelationType.ASSOCIATED_WITH)

    content_node = g.add_node(TaxonomyNode(
        name="ContentNode",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/04_node_types.md",
        parent_id=core_nodes.id,
        status=Status.DOCUMENTED,
        properties=["size", "extension", "modified_time", "created_time", "accessed_time", "content"],
        methods=["extract_content", "get_content_type"],
    ))
    g.add_relation(content_node.id, fs_node.id, RelationType.INHERITS)
    g.add_relation(content_node.id, absolute_path.id, RelationType.ASSOCIATED_WITH)

    folder_node = g.add_node(TaxonomyNode(
        name="FolderNode",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/04_node_types.md",
        parent_id=core_nodes.id,
        status=Status.DOCUMENTED,
        properties=["file_children", "folder_children"],
        methods=["add_file_child", "add_folder_child", "remove_child"],
    ))
    g.add_relation(folder_node.id, fs_node.id, RelationType.INHERITS)

    starting_point = g.add_node(TaxonomyNode(
        name="StartingPointNode",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/04_node_types.md",
        parent_id=core_nodes.id,
        status=Status.DOCUMENTED,
        properties=["depth=0(frozen)", "original_name"],
        methods=["normalize_path", "resolve_relative"],
    ))
    g.add_relation(starting_point.id, folder_node.id, RelationType.INHERITS)

    # ── Content (Polymorphic) ──

    content_domain = g.add_node(TaxonomyNode(
        name="ContentSystem",
        node_type=NodeType.CONCEPT,
        domain=DomainType.ENTITY,
        source_file="System_Entities/06_content_component.md",
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
    ))

    content_base = g.add_node(TaxonomyNode(
        name="ContentBase",
        node_type=NodeType.ABSTRACT_CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/06_content_component.md",
        parent_id=content_domain.id,
        status=Status.DOCUMENTED,
        properties=["file_id", "raw_data", "content_hash", "content_size", "mime_type", "embedding_id"],
        methods=["load_from_path", "compute_hash", "detect_type", "get_preview", "validate"],
    ))

    for cname, props in [
        ("TextContent", ["encoding", "text_content", "line_count"]),
        ("CodeContent", ["encoding", "text_content", "line_count", "language", "has_syntax_errors", "imports", "functions"]),
        ("MarkupContent", ["encoding", "text_content", "markup_type", "is_well_formed", "root_tag"]),
        ("DataContent", ["data_format", "row_count", "column_count", "columns", "schema"]),
        ("BinaryContent", ["is_executable", "magic_bytes"]),
        ("ImageContent", ["width", "height", "color_mode", "has_alpha"]),
    ]:
        node = g.add_node(TaxonomyNode(
            name=cname,
            node_type=NodeType.CLASS,
            domain=DomainType.ENTITY,
            source_file="System_Entities/06_content_component.md",
            parent_id=content_domain.id,
            status=Status.DOCUMENTED,
            properties=props,
        ))
        g.add_relation(node.id, content_base.id, RelationType.INHERITS)

    content_factory = g.add_node(TaxonomyNode(
        name="ContentFactory",
        node_type=NodeType.FACTORY,
        domain=DomainType.ENTITY,
        source_file="System_Entities/06_content_component.md",
        parent_id=content_domain.id,
        status=Status.DOCUMENTED,
        methods=["create", "register"],
    ))
    g.add_relation(content_factory.id, content_base.id, RelationType.CREATES)

    # ── Structural ──

    layer = g.add_node(TaxonomyNode(
        name="Layer",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/03_layer_entity.md",
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
        properties=["depth", "name", "file_count", "folder_count", "total_size", "node_ids", "insights"],
        methods=["compute_stats", "add_insight", "add_node", "remove_node"],
    ))
    g.add_relation(layer.id, versioned_mixin.id, RelationType.INHERITS)

    # ── Semantic & Contextual ──

    semantic_domain = g.add_node(TaxonomyNode(
        name="SemanticAndContext",
        node_type=NodeType.CONCEPT,
        domain=DomainType.ENTITY,
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
    ))

    semantic_relation = g.add_node(TaxonomyNode(
        name="SemanticRelation",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/05_semantic_relations.md",
        parent_id=semantic_domain.id,
        status=Status.DOCUMENTED,
        properties=["id", "relation_type", "source_id", "target_id", "direction", "confidence", "tags", "metadata"],
        methods=["reverse"],
    ))
    g.add_relation(semantic_relation.id, versioned_mixin.id, RelationType.INHERITS)

    node_semantic_reg = g.add_node(TaxonomyNode(
        name="NodeSemanticRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.ENTITY,
        source_file="System_Entities/05_semantic_relations.md",
        parent_id=semantic_domain.id,
        status=Status.DOCUMENTED,
        properties=["node_id", "outbound", "inbound"],
        methods=["add_relation", "remove_relation", "get_relations_of_type", "get_related_nodes", "count"],
    ))

    semantic_relation_reg = g.add_node(TaxonomyNode(
        name="SemanticRelationRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.ENTITY,
        source_file="System_Entities/05_semantic_relations.md",
        parent_id=semantic_domain.id,
        status=Status.DOCUMENTED,
        properties=["relations", "type_index", "source_index", "target_index"],
        methods=["add_relation", "remove_relation", "get_relation", "get_relations_by_type",
                 "get_relations_from_node", "get_relations_to_node", "get_connected_nodes",
                 "find_path", "get_subgraph"],
    ))

    context = g.add_node(TaxonomyNode(
        name="Context",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/08_context_system.md",
        parent_id=semantic_domain.id,
        status=Status.DOCUMENTED,
        properties=["id", "name", "description", "scope", "participants", "semantic_relations", "tags", "metadata"],
        methods=["add_participant", "remove_participant", "add_relation", "remove_relation",
                 "get_participant_nodes", "get_relations"],
    ))
    g.add_relation(context.id, versioned_mixin.id, RelationType.INHERITS)

    context_reg = g.add_node(TaxonomyNode(
        name="ContextRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.ENTITY,
        source_file="System_Entities/08_context_system.md",
        parent_id=semantic_domain.id,
        status=Status.DOCUMENTED,
        properties=["contexts", "name_index"],
        methods=["create_context", "get_context", "get_context_by_name", "delete_context",
                 "add_participant", "remove_participant", "add_relation_to_context",
                 "get_contexts_for_node", "get_contexts_for_relation", "find_overlap"],
    ))

    # ── Embeddings ──

    embedding_domain = g.add_node(TaxonomyNode(
        name="EmbeddingSystem",
        node_type=NodeType.CONCEPT,
        domain=DomainType.ENTITY,
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
    ))

    embedding = g.add_node(TaxonomyNode(
        name="Embedding",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        source_file="System_Entities/09_embeddings.md",
        parent_id=embedding_domain.id,
        status=Status.DOCUMENTED,
        properties=["id", "source_file_id", "vector", "model", "dimensions", "similarity_metric", "content_hash", "created_at"],
    ))
    g.add_relation(embedding.id, versioned_mixin.id, RelationType.INHERITS)

    embedding_reg = g.add_node(TaxonomyNode(
        name="EmbeddingRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.ENTITY,
        source_file="System_Entities/09_embeddings.md",
        parent_id=embedding_domain.id,
        status=Status.DOCUMENTED,
        properties=["embeddings", "file_id_index"],
        methods=["add_embedding", "get_embedding", "get_embedding_for_file",
                 "find_similar", "find_similar_by_vector", "compute_similarity", "bulk_similarity"],
    ))

    # ── Central Registry ──

    fs_registry = g.add_node(TaxonomyNode(
        name="FileSystemRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.ENTITY,
        source_file="System_Entities/07_registry.md",
        parent_id=entities_domain.id,
        status=Status.DOCUMENTED,
        properties=["nodes", "layers", "starting_point", "file_nodes", "folder_nodes",
                    "semantic_relations", "contexts"],
        methods=["add_node", "get_node", "get_layer", "get_nodes_at_depth",
                 "compute_relative_between", "compute_relative_from_starting_point",
                 "get_insights", "mark_deleted", "mark_renamed"],
    ))
    g.add_relation(fs_registry.id, semantic_relation_reg.id, RelationType.COMPOSES)
    g.add_relation(fs_registry.id, context_reg.id, RelationType.COMPOSES)
    g.add_relation(fs_registry.id, embedding_reg.id, RelationType.COMPOSES)

    # ══════════════════════════════════════════
    # DOMAIN: INFRASTRUCTURE LAYERS
    # ══════════════════════════════════════════

    infra_domain = g.add_node(TaxonomyNode(
        name="InfrastructureLayers",
        node_type=NodeType.CONCEPT,
        domain=DomainType.LAYER,
        source_file="System_Layers/",
        status=Status.DOCUMENTED,
    ))

    # ── Persistence ──

    persistence = g.add_node(TaxonomyNode(
        name="PersistenceLayer",
        node_type=NodeType.CONCEPT,
        domain=DomainType.LAYER,
        source_file="System_Layers/10_persistence_layer.md",
        parent_id=infra_domain.id,
        status=Status.DOCUMENTED,
    ))

    persistence_adapter = g.add_node(TaxonomyNode(
        name="PersistenceAdapter",
        node_type=NodeType.ABSTRACT_CLASS,
        domain=DomainType.LAYER,
        source_file="System_Layers/10_persistence_layer.md",
        parent_id=persistence.id,
        status=Status.DOCUMENTED,
        methods=["initialize", "save_registry", "load_registry", "save_node",
                 "load_node", "delete_node", "save_layer", "load_layer",
                 "save_context", "load_context", "save_embedding", "load_embedding", "close"],
    ))

    for adapter in ["GraphDBAdapter", "RelationalDBAdapter", "NoSQLAdapter", "DiskFileAdapter"]:
        node = g.add_node(TaxonomyNode(
            name=adapter,
            node_type=NodeType.ADAPTER,
            domain=DomainType.LAYER,
            source_file="System_Layers/10_persistence_layer.md",
            parent_id=persistence.id,
            status=Status.DOCUMENTED,
        ))
        g.add_relation(node.id, persistence_adapter.id, RelationType.IMPLEMENTS)

    g.add_relation(fs_registry.id, persistence_adapter.id, RelationType.DEPENDS_ON)

    # ── Cache ──

    cache_layer = g.add_node(TaxonomyNode(
        name="CacheLayer",
        node_type=NodeType.CONCEPT,
        domain=DomainType.LAYER,
        source_file="System_Layers/11_cache_layer.md",
        parent_id=infra_domain.id,
        status=Status.DOCUMENTED,
    ))

    cache_adapter = g.add_node(TaxonomyNode(
        name="CacheAdapter",
        node_type=NodeType.ABSTRACT_CLASS,
        domain=DomainType.LAYER,
        source_file="System_Layers/11_cache_layer.md",
        parent_id=cache_layer.id,
        status=Status.DOCUMENTED,
        methods=["get", "set", "delete", "exists", "clear", "get_stats"],
    ))

    for cache in ["EmbeddingCacheAdapter", "NodeCacheAdapter", "GraphCacheAdapter"]:
        node = g.add_node(TaxonomyNode(
            name=cache,
            node_type=NodeType.ADAPTER,
            domain=DomainType.LAYER,
            source_file="System_Layers/11_cache_layer.md",
            parent_id=cache_layer.id,
            status=Status.DOCUMENTED,
        ))
        g.add_relation(node.id, cache_adapter.id, RelationType.IMPLEMENTS)

    # ── Presentation ──

    presentation = g.add_node(TaxonomyNode(
        name="PresentationLayer",
        node_type=NodeType.CONCEPT,
        domain=DomainType.LAYER,
        source_file="System_Layers/14_presentation_layer.md",
        parent_id=infra_domain.id,
        status=Status.DOCUMENTED,
    ))

    cli_presenter = g.add_node(TaxonomyNode(
        name="CLIPresenter",
        node_type=NodeType.CLASS,
        domain=DomainType.LAYER,
        source_file="System_Layers/14_presentation_layer.md",
        parent_id=presentation.id,
        status=Status.DOCUMENTED,
        methods=["scan", "show_layers", "show_context", "find_similar", "export", "show_graph_stats"],
    ))
    g.add_relation(cli_presenter.id, fs_registry.id, RelationType.DEPENDS_ON)

    # ── Artifacts/Export ──

    artifacts = g.add_node(TaxonomyNode(
        name="ArtifactSystem",
        node_type=NodeType.CONCEPT,
        domain=DomainType.LAYER,
        source_file="System_Layers/15_artifacts_export.md",
        parent_id=infra_domain.id,
        status=Status.DOCUMENTED,
    ))

    artifact_reg = g.add_node(TaxonomyNode(
        name="ArtifactRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.LAYER,
        source_file="System_Layers/15_artifacts_export.md",
        parent_id=artifacts.id,
        status=Status.DOCUMENTED,
        methods=["create_artifact", "get_artifact", "delete_artifact", "list_artifacts"],
    ))

    # ══════════════════════════════════════════
    # DOMAIN: CROSS-DOMAIN CONCEPTS
    # ══════════════════════════════════════════

    cross_domain = g.add_node(TaxonomyNode(
        name="CrossDomainConcepts",
        node_type=NodeType.CONCEPT,
        domain=DomainType.CROSS_DOMAIN,
        source_file="System_Domain_By_Layer/",
        status=Status.DOCUMENTED,
    ))

    for name, file, status_val in [
        ("PathHandling", "System_Domain_By_Layer/12_path_handling.md", Status.DOCUMENTED),
        ("InsightsAndAnalytics", "System_Domain_By_Layer/13_insights_analytics.md", Status.DOCUMENTED),
        ("Configuration", "System_Domain_By_Layer/16_configuration.md", Status.DOCUMENTED),
        ("ModuleStructure", "System_Domain_By_Layer/17_module_structure.md", Status.DOCUMENTED),
        ("StateMachine", "System_Domain_By_Layer/18_state_machine.md", Status.DOCUMENTED),
        ("ArchitectureDecisions", "System_Domain_By_Layer/19_architecture_decisions.md", Status.DOCUMENTED),
        ("AbstractTemplatePattern", "System_Domain_By_Layer/21_abstract_template_pattern.md", Status.DOCUMENTED),
    ]:
        g.add_node(TaxonomyNode(
            name=name,
            node_type=NodeType.CONCEPT,
            domain=DomainType.CROSS_DOMAIN,
            source_file=file,
            parent_id=cross_domain.id,
            status=status_val,
        ))

    # ── Config sub-entities ──

    config_node = g.get_node_by_name("Configuration")
    for cfg in ["PersistenceConfig", "CacheConfig", "EmbeddingConfig", "ScanConfig"]:
        g.add_node(TaxonomyNode(
            name=cfg,
            node_type=NodeType.CONFIG,
            domain=DomainType.CROSS_DOMAIN,
            source_file="System_Domain_By_Layer/16_configuration.md",
            parent_id=config_node.id if config_node else None,
            status=Status.DOCUMENTED,
        ))

    # ══════════════════════════════════════════
    # DOMAIN: OPERATIONAL PIPELINES
    # ══════════════════════════════════════════

    pipelines_domain = g.add_node(TaxonomyNode(
        name="OperationalPipelines",
        node_type=NodeType.CONCEPT,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/",
        status=Status.DOCUMENTED,
    ))

    # ── Pipeline Core Framework ──

    pipeline_core = g.add_node(TaxonomyNode(
        name="PipelineCoreFramework",
        node_type=NodeType.CONCEPT,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipelines_domain.id,
        status=Status.DOCUMENTED,
    ))

    stage = g.add_node(TaxonomyNode(
        name="Stage",
        node_type=NodeType.ABSTRACT_CLASS,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        properties=["name", "is_optional"],
        methods=["execute", "on_success", "on_failure"],
    ))

    stage_context = g.add_node(TaxonomyNode(
        name="StageContext",
        node_type=NodeType.MODEL,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        properties=["pipeline_id", "status", "metadata", "errors", "started_at", "completed_at", "data"],
    ))

    stage_result = g.add_node(TaxonomyNode(
        name="StageResult",
        node_type=NodeType.MODEL,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        properties=["outcome", "data", "message"],
    ))

    pipeline_base = g.add_node(TaxonomyNode(
        name="Pipeline",
        node_type=NodeType.ABSTRACT_CLASS,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        methods=["build_stages", "execute"],
    ))
    g.add_relation(pipeline_base.id, stage.id, RelationType.DEPENDS_ON)

    pipeline_reg = g.add_node(TaxonomyNode(
        name="PipelineRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        methods=["register_pipeline", "get_pipeline", "execute", "get_history"],
    ))

    processing_unit_reg = g.add_node(TaxonomyNode(
        name="ProcessingUnitRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        methods=["get", "register"],
    ))

    composite_pipeline = g.add_node(TaxonomyNode(
        name="CompositePipeline",
        node_type=NodeType.CLASS,
        domain=DomainType.PIPELINE,
        source_file="Operational_Pipelines/pipeline_core_concepts.md",
        parent_id=pipeline_core.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
    ))
    g.add_relation(composite_pipeline.id, pipeline_base.id, RelationType.INHERITS)

    # ── Individual Pipelines ──

    for pname, stages_list, file in [
        ("ScanPipeline", [
            "ValidateStartingPoint", "CreateStartingPointNode", "InitializeRegistry",
            "TraverseDirectory", "CreateNodes", "WireRelationships", "AssignLayers",
            "LoadContent", "ComputeLayerStats", "BuildPathRegistry", "PersistRegistry",
        ], "Operational_Pipelines/pipeline_scan.md"),
        ("DiffPipeline", [
            "LoadPersistedRegistry", "RescanFilesystem", "BuildIndexMaps",
            "DetectCreates", "DetectDeletes", "DetectRenames", "DetectMoves",
            "DetectContentChanges", "MarkUnchanged", "ApplyDiffToRegistry",
            "InvalidateCaches",
        ], "Operational_Pipelines/pipeline_diff.md"),
        ("QueryPipeline", [
            "ParseQuery", "CheckCache", "ResolveTargets", "FetchData",
            "TransformData", "ComputeMetrics", "FormatOutput", "StoreCache",
        ], "Operational_Pipelines/pipeline_query.md"),
        ("MutationPipeline", [
            "ValidateMutation", "CheckStateTransition", "AcquireLock",
            "ExecuteMutation", "CascadeUpdate", "BumpVersions",
            "InvalidateCaches", "AuditLog", "ReleaseLock", "PersistChange",
        ], "Operational_Pipelines/pipeline_mutation.md"),
        ("EmbeddingPipeline", [
            "FilterEmbeddableFiles", "ExtractTextContent", "ComputeContentHashes",
            "CheckEmbeddingCache", "BatchEncode", "RegisterEmbeddings",
            "UpdateSimilarityIndex", "CacheEmbeddings",
        ], "Operational_Pipelines/pipeline_embedding.md"),
        ("SemanticDiscoveryPipeline", [
            "ParseImports", "ResolveImportTargets", "CreateImportRelations",
            "ComputeSimilarity", "CreateSimilarityRelations",
            "DetectDependencyClusters", "AutoCreateContexts", "PruneOrphanRelations",
        ], "Operational_Pipelines/pipeline_semantic_discovery.md"),
        ("PersistenceSyncPipeline", [
            "DetectDirtyEntities", "AcquireSaveLock", "PrepareSaveBatch",
            "WriteToStorage", "VerifyIntegrity", "UpdateLastSavedMarker",
            "ReleaseSaveLock", "CompactStorage",
        ], "Operational_Pipelines/pipeline_persistence_sync.md"),
        ("ExportPipeline", [
            "SnapshotRegistry", "ComputeSummary", "SerializeData",
            "ApplyTransform", "WriteOutput", "RegisterArtifact",
        ], "Operational_Pipelines/pipeline_export.md"),
    ]:
        pipeline = g.add_node(TaxonomyNode(
            name=pname,
            node_type=NodeType.PIPELINE,
            domain=DomainType.PIPELINE,
            source_file=file,
            parent_id=pipelines_domain.id,
            status=Status.DOCUMENTED,
        ))
        g.add_relation(pipeline.id, pipeline_base.id, RelationType.INHERITS)

        for sname in stages_list:
            stage_node = g.add_node(TaxonomyNode(
                name=sname,
                node_type=NodeType.STAGE_CONTRACT,
                domain=DomainType.PIPELINE,
                source_file=file,
                parent_id=pipeline.id,
                status=Status.DOCUMENTED,
            ))
            g.add_relation(stage_node.id, stage.id, RelationType.IMPLEMENTS)

    # ══════════════════════════════════════════
    # Cross-domain dependency edges
    # ══════════════════════════════════════════

    g.add_relation(fs_registry.id, cache_adapter.id, RelationType.DEPENDS_ON)
    g.add_relation(fs_registry.id, layer.id, RelationType.COMPOSES)

    return g
