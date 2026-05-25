"""
Stratum — Sub-Graph: Error Handling & Recovery
===============================================
Document: docs/Error_Handling_Recovery/error_handling_recovery.md
Sub-Agent: automated
Date: 2026-05-18
"""

import sys
import os
_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_DIR = os.path.normpath(os.path.join(_SELF_DIR, "..", ".."))
if _PROJECT_DIR not in sys.path:
    sys.path.insert(0, _PROJECT_DIR)

from taxonomy import (
    TaxonomySubGraph, TaxonomyNode, TaxonomyEdge,
    DomainType, NodeType, RelationType, Status,
)


def build_subgraph(parent_graph) -> TaxonomySubGraph:
    sg = TaxonomySubGraph("ErrorHandlingRecovery", parent_graph)

    source_file = "docs/Error_Handling_Recovery/error_handling_recovery.md"

    # ══════════════════════════════════════════
    # ENUMS
    # ══════════════════════════════════════════

    error_severity = sg.add_node(TaxonomyNode(
        name="ErrorSeverity",
        node_type=NodeType.ENUM,
        domain=DomainType.ENUM,
        description="Severity levels: CRITICAL, FATAL, RECOVERABLE, WARNING, INFO",
        source_file=source_file,
        status=Status.DOCUMENTED,
        tags=["enum", "error", "severity"],
    ))

    error_category = sg.add_node(TaxonomyNode(
        name="ErrorCategory",
        node_type=NodeType.ENUM,
        domain=DomainType.ENUM,
        description="Error categories: SCAN, PERSISTENCE, CACHE, PIPELINE, QUERY, DISCOVERY",
        source_file=source_file,
        status=Status.DOCUMENTED,
        tags=["enum", "error", "category"],
    ))

    error_source = sg.add_node(TaxonomyNode(
        name="ErrorSource",
        node_type=NodeType.ENUM,
        domain=DomainType.ENUM,
        description="Error sources: FILESYSTEM, NETWORK, MEMORY, MODEL, CONFIG",
        source_file=source_file,
        status=Status.DOCUMENTED,
        tags=["enum", "error", "source"],
    ))

    fail_mode = sg.add_node(TaxonomyNode(
        name="FailMode",
        node_type=NodeType.ENUM,
        domain=DomainType.ENUM,
        description="Fail mode: FAIL_FAST, FAIL_SAFE",
        source_file=source_file,
        status=Status.DOCUMENTED,
        tags=["enum", "fail", "mode"],
    ))

    # ══════════════════════════════════════════
    # CORE ERROR TRACKING
    # ══════════════════════════════════════════

    error_record = sg.add_node(TaxonomyNode(
        name="ErrorRecord",
        node_type=NodeType.CLASS,
        domain=DomainType.ENTITY,
        description="Individual error occurrence with severity, category, source, and recovery metadata",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["id", "severity", "category", "source", "timestamp", "message",
                     "pipeline_name", "stage_name", "recovery_attempted", "recovered",
                     "recovery_strategy", "recovery_outcome", "retry_count", "checksum"],
        methods=["bump_version", "mark_state"],
        tags=["error", "record", "tracking"],
    ))

    error_registry = sg.add_node(TaxonomyNode(
        name="ErrorRegistry",
        node_type=NodeType.REGISTRY,
        domain=DomainType.CROSS_DOMAIN,
        description="Central registry tracking all errors, recovery attempts, and outcomes",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["records", "category_index", "severity_index", "pipeline_index"],
        methods=["record", "get", "mark_recovered", "get_by_category",
                 "get_by_severity", "get_by_pipeline", "get_unrecovered",
                 "recovery_rate", "summary"],
        tags=["registry", "error", "tracking"],
    ))

    recovery_policy = sg.add_node(TaxonomyNode(
        name="RecoveryPolicy",
        node_type=NodeType.CONFIG,
        domain=DomainType.CROSS_DOMAIN,
        description="Per-pipeline error handling configuration: retry limits, circuit breaker threshold, fail mode",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["pipeline_name", "max_retries", "base_delay_seconds",
                     "max_delay_seconds", "jitter", "circuit_breaker_threshold",
                     "circuit_breaker_reset_seconds", "fail_mode",
                     "fallback_providers", "excluded_categories", "excluded_sources"],
        tags=["config", "policy", "recovery"],
    ))

    # ══════════════════════════════════════════
    # RECOVERY STRATEGIES
    # ══════════════════════════════════════════

    recovery_strategy = sg.add_node(TaxonomyNode(
        name="RecoveryStrategy",
        node_type=NodeType.ABSTRACT_CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Abstract template for all recovery strategies: can_handle, execute, reset",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "enabled", "priority"],
        methods=["can_handle", "execute", "reset"],
        tags=["strategy", "abstract", "recovery"],
    ))

    retry_strategy = sg.add_node(TaxonomyNode(
        name="RetryStrategy",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Retry with exponential backoff + jitter for transient errors",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "max_retries", "base_delay", "max_delay", "jitter_range"],
        methods=["can_handle", "execute", "reset", "compute_delay"],
        tags=["strategy", "retry", "backoff"],
    ))

    circuit_breaker = sg.add_node(TaxonomyNode(
        name="CircuitBreaker",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Circuit Breaker pattern: closed → open → half-open state machine for failure prevention",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "failure_threshold", "reset_timeout",
                     "half_open_max_retries", "state", "failure_count"],
        methods=["can_handle", "execute", "reset"],
        tags=["strategy", "circuit_breaker", "pattern"],
    ))

    fallback_handler = sg.add_node(TaxonomyNode(
        name="FallbackHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Fallback strategy: return default values when primary operation fails",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "default_providers"],
        methods=["can_handle", "execute", "register_default", "reset"],
        tags=["strategy", "fallback", "degraded"],
    ))

    graceful_degradation = sg.add_node(TaxonomyNode(
        name="GracefulDegradation",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Feature-level graceful degradation: disable non-critical features while keeping core operational",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "degraded_features"],
        methods=["can_handle", "execute", "is_feature_enabled", "enabled_features",
                 "degraded_features_list", "reset"],
        tags=["strategy", "degradation", "graceful"],
    ))

    # ══════════════════════════════════════════
    # RECOVERY PIPELINE
    # ══════════════════════════════════════════

    recovery_pipeline = sg.add_node(TaxonomyNode(
        name="RecoveryPipeline",
        node_type=NodeType.PIPELINE,
        domain=DomainType.PIPELINE,
        description="Pipeline that handles errors: detect → classify → select → execute → verify → log",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["registry", "strategies"],
        methods=["build_stages", "handle"],
        tags=["pipeline", "recovery", "error"],
    ))

    detect_error = sg.add_node(TaxonomyNode(
        name="DetectError",
        node_type=NodeType.STAGE_CONTRACT,
        domain=DomainType.PIPELINE,
        description="Stage: wrap raw exceptions into structured ErrorRecord with severity, category, source",
        source_file=source_file,
        parent_id=recovery_pipeline.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
        tags=["stage", "detect", "error"],
    ))

    classify_error = sg.add_node(TaxonomyNode(
        name="ClassifyError",
        node_type=NodeType.STAGE_CONTRACT,
        domain=DomainType.PIPELINE,
        description="Stage: classify error against RecoveryPolicy, determine fail-mode, check exclusions",
        source_file=source_file,
        parent_id=recovery_pipeline.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
        tags=["stage", "classify", "policy"],
    ))

    select_strategy = sg.add_node(TaxonomyNode(
        name="SelectStrategy",
        node_type=NodeType.STAGE_CONTRACT,
        domain=DomainType.PIPELINE,
        description="Stage: select the best recovery strategy by priority and can_handle check",
        source_file=source_file,
        parent_id=recovery_pipeline.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
        tags=["stage", "select", "strategy"],
    ))

    execute_recovery = sg.add_node(TaxonomyNode(
        name="ExecuteRecovery",
        node_type=NodeType.STAGE_CONTRACT,
        domain=DomainType.PIPELINE,
        description="Stage: execute the selected recovery strategy, record attempt and outcome",
        source_file=source_file,
        parent_id=recovery_pipeline.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
        tags=["stage", "execute", "recovery"],
    ))

    verify_recovery = sg.add_node(TaxonomyNode(
        name="VerifyRecovery",
        node_type=NodeType.STAGE_CONTRACT,
        domain=DomainType.PIPELINE,
        description="Stage: verify recovery success via checksum, read-back, or status probe",
        source_file=source_file,
        parent_id=recovery_pipeline.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
        tags=["stage", "verify", "validation"],
    ))

    log_recovery = sg.add_node(TaxonomyNode(
        name="LogRecovery",
        node_type=NodeType.STAGE_CONTRACT,
        domain=DomainType.PIPELINE,
        description="Stage: log the recovery attempt, outcome, and update ErrorRegistry",
        source_file=source_file,
        parent_id=recovery_pipeline.id,
        status=Status.DOCUMENTED,
        methods=["execute"],
        tags=["stage", "log", "audit"],
    ))

    # ══════════════════════════════════════════
    # STATE RECOVERY
    # ══════════════════════════════════════════

    corruption_detector = sg.add_node(TaxonomyNode(
        name="CorruptionDetector",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Detects corruption via checksum verification, structural validation, and boundary checks",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["registry", "checksum_algo"],
        methods=["verify_node_integrity", "verify_registry_integrity",
                 "detect_truncation"],
        tags=["state", "corruption", "validation"],
    ))

    auto_repair_manager = sg.add_node(TaxonomyNode(
        name="AutoRepairManager",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Auto-repair strategies: rebuild index, reload from disk, recompute hash, rollback checkpoint",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["registry"],
        methods=["rebuild_index", "reload_from_disk", "recompute_hash",
                 "rollback_to_checkpoint", "repair_corrupted_file"],
        tags=["state", "repair", "recovery"],
    ))

    snapshot_rollback = sg.add_node(TaxonomyNode(
        name="SnapshotRollback",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Checkpoint-based rollback: create, restore, list checkpoints with integrity verification",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["checkpoint_dir"],
        methods=["create_checkpoint", "restore_from_checkpoint",
                 "list_checkpoints"],
        tags=["state", "rollback", "checkpoint"],
    ))

    partial_scan_recovery = sg.add_node(TaxonomyNode(
        name="PartialScanRecovery",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Save scan progress and resume from last checkpoint for large directory trees",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["progress_file"],
        methods=["save_progress", "load_progress", "resume_from_checkpoint",
                 "clear_progress"],
        tags=["state", "scan", "resume"],
    ))

    # ══════════════════════════════════════════
    # EDGE CASE HANDLERS
    # ══════════════════════════════════════════

    permission_denied_handler = sg.add_node(TaxonomyNode(
        name="PermissionDeniedHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Skip inaccessible paths during scan, report summary at end",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "skipped_paths"],
        methods=["can_handle", "execute", "report_summary", "reset"],
        tags=["handler", "permission", "scan"],
    ))

    broken_symlink_handler = sg.add_node(TaxonomyNode(
        name="BrokenSymlinkHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Detect and skip broken symlinks during scan, log warnings",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "broken_symlinks"],
        methods=["can_handle", "execute", "reset"],
        tags=["handler", "symlink", "scan"],
    ))

    corrupted_persistence_handler = sg.add_node(TaxonomyNode(
        name="CorruptedPersistenceHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Detect corrupted persistence files, auto-rename, recreate from checkpoint",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority"],
        methods=["can_handle", "execute", "reset"],
        tags=["handler", "persistence", "corruption"],
    ))

    embedding_unavailable_handler = sg.add_node(TaxonomyNode(
        name="EmbeddingModelUnavailableHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Graceful skip when embedding model is unavailable, continue pipeline without embeddings",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority"],
        methods=["can_handle", "execute", "reset"],
        tags=["handler", "embedding", "model"],
    ))

    memory_limit_handler = sg.add_node(TaxonomyNode(
        name="MemoryLimitHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Stream large files instead of loading entirely, skip if exceeding threshold",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "max_file_bytes"],
        methods=["can_handle", "execute", "reset"],
        tags=["handler", "memory", "stream"],
    ))

    concurrent_access_handler = sg.add_node(TaxonomyNode(
        name="ConcurrentAccessHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Lock timeout retry with backoff, abort after max attempts",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "max_lock_retries"],
        methods=["can_handle", "execute", "reset"],
        tags=["handler", "concurrent", "lock"],
    ))

    recursive_symlink_handler = sg.add_node(TaxonomyNode(
        name="RecursiveSymlinkHandler",
        node_type=NodeType.CLASS,
        domain=DomainType.CROSS_DOMAIN,
        description="Detect recursive symlink loops via inode tracking, enforce max_depth",
        source_file=source_file,
        status=Status.DOCUMENTED,
        properties=["name", "priority", "max_depth", "visited_inodes"],
        methods=["can_handle", "execute", "reset"],
        tags=["handler", "symlink", "recursion"],
    ))

    # ══════════════════════════════════════════
    # INTERNAL EDGES
    # ══════════════════════════════════════════

    # Strategy hierarchy
    for cls_node in [retry_strategy, circuit_breaker, fallback_handler, graceful_degradation]:
        sg.edges.append(TaxonomyEdge(
            source_id=cls_node.id,
            target_id=recovery_strategy.id,
            relation=RelationType.INHERITS,
        ))

    # Edge case handlers implement RecoveryStrategy
    for handler in [permission_denied_handler, broken_symlink_handler,
                    corrupted_persistence_handler, embedding_unavailable_handler,
                    memory_limit_handler, concurrent_access_handler,
                    recursive_symlink_handler]:
        sg.edges.append(TaxonomyEdge(
            source_id=handler.id,
            target_id=recovery_strategy.id,
            relation=RelationType.IMPLEMENTS,
        ))

    # Error Registry relationships
    sg.edges.append(TaxonomyEdge(
        source_id=error_registry.id,
        target_id=error_record.id,
        relation=RelationType.COMPOSES,
    ))
    sg.edges.append(TaxonomyEdge(
        source_id=error_registry.id,
        target_id=recovery_policy.id,
        relation=RelationType.DEPENDS_ON,
    ))

    # Pipeline stage flow
    stages = [detect_error, classify_error, select_strategy,
              execute_recovery, verify_recovery, log_recovery]
    for i in range(len(stages) - 1):
        sg.edges.append(TaxonomyEdge(
            source_id=stages[i].id,
            target_id=stages[i + 1].id,
            relation=RelationType.FLOWS_TO,
        ))

    # Pipeline depends on strategies
    sg.edges.append(TaxonomyEdge(
        source_id=recovery_pipeline.id,
        target_id=recovery_strategy.id,
        relation=RelationType.DEPENDS_ON,
    ))

    # State recovery internal flow
    sg.edges.append(TaxonomyEdge(
        source_id=corruption_detector.id,
        target_id=auto_repair_manager.id,
        relation=RelationType.TRIGGERS,
    ))
    sg.edges.append(TaxonomyEdge(
        source_id=snapshot_rollback.id,
        target_id=auto_repair_manager.id,
        relation=RelationType.DEPENDS_ON,
    ))
    sg.edges.append(TaxonomyEdge(
        source_id=partial_scan_recovery.id,
        target_id=auto_repair_manager.id,
        relation=RelationType.DEPENDS_ON,
    ))

    # ══════════════════════════════════════════
    # BRIDGES TO MAIN TAXONOMY
    # ══════════════════════════════════════════

    # Enums bridge to Enums concept
    for enum_node in [error_severity, error_category, error_source, fail_mode]:
        sg.bridge(enum_node.id, "Enums", RelationType.DEPENDS_ON)

    # Core tracking bridges
    sg.bridge(error_record.id, "VersionedMixin", RelationType.INHERITS)
    sg.bridge(error_registry.id, "FileSystemRegistry", RelationType.DEPENDS_ON)
    sg.bridge(recovery_policy.id, "ScanConfig", RelationType.DEPENDS_ON)

    # Strategy bridges
    sg.bridge(recovery_strategy.id, "PipelineRegistry", RelationType.DEPENDS_ON)
    sg.bridge(retry_strategy.id, "PersistenceAdapter", RelationType.DEPENDS_ON)
    sg.bridge(circuit_breaker.id, "CacheAdapter", RelationType.DEPENDS_ON)
    sg.bridge(fallback_handler.id, "ContentBase", RelationType.DEPENDS_ON)
    sg.bridge(graceful_degradation.id, "Stage", RelationType.DEPENDS_ON)

    # Pipeline bridges
    sg.bridge(recovery_pipeline.id, "Pipeline", RelationType.INHERITS)
    for stage_node in stages:
        sg.bridge(stage_node.id, "Stage", RelationType.IMPLEMENTS)

    # State recovery bridges
    sg.bridge(corruption_detector.id, "PersistenceAdapter", RelationType.DEPENDS_ON)
    sg.bridge(auto_repair_manager.id, "EmbeddingRegistry", RelationType.DEPENDS_ON)
    sg.bridge(snapshot_rollback.id, "PersistenceSyncPipeline", RelationType.DEPENDS_ON)
    sg.bridge(partial_scan_recovery.id, "ScanPipeline", RelationType.DEPENDS_ON)

    # Edge case handler bridges
    sg.bridge(permission_denied_handler.id, "ScanPipeline", RelationType.DEPENDS_ON)
    sg.bridge(broken_symlink_handler.id, "ScanPipeline", RelationType.DEPENDS_ON)
    sg.bridge(corrupted_persistence_handler.id, "PersistenceAdapter", RelationType.DEPENDS_ON)
    sg.bridge(embedding_unavailable_handler.id, "EmbeddingRegistry", RelationType.DEPENDS_ON)
    sg.bridge(memory_limit_handler.id, "ContentBase", RelationType.DEPENDS_ON)
    sg.bridge(concurrent_access_handler.id, "MutationPipeline", RelationType.DEPENDS_ON)
    sg.bridge(recursive_symlink_handler.id, "ScanPipeline", RelationType.DEPENDS_ON)

    return sg


# Self-validation
if __name__ == "__main__":
    from taxonomy.main import build_main_taxonomy
    main = build_main_taxonomy()
    sg = build_subgraph(main)
    report = sg.coverage_check()
    errors = sg.validate_references()

    # Additional validation
    merge_errors = [
        f"Name collision: '{name}'"
        for name in sg._name_index
        if name in main._name_index
    ]

    print(f"Coverage: {report}")
    print(f"Reference errors: {errors}")
    print(f"Merge errors: {merge_errors}")

    assert not errors, f"Validation failed: {errors}"
    assert not merge_errors, f"Name collisions: {merge_errors}"
    assert report["bridges"] >= 1, "Must have at least one bridge"
    print(f"[OK] Valid: {report['nodes']} nodes, {report['bridges']} bridges")

    # Validate all nodes have required fields
    for node in sg.nodes.values():
        assert node.name, f"Node {node.id} missing name"
        assert node.node_type, f"Node {node.name} missing node_type"
        assert node.domain, f"Node {node.name} missing domain"
        assert node.source_file, f"Node {node.name} missing source_file"
        assert node.status != Status.MISSING, f"Node {node.name} is MISSING"
    print("[OK] All nodes have required fields")

    main.merge_subgraph(sg)
    main.validate()
    print(f"Main taxonomy after merge: {len(main.nodes)} nodes, {len(main.edges)} edges")
