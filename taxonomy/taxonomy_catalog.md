# Stratum — Taxonomy Catalog & Sub-Agent Guide

**Purpose**: This document is the **binding reference** for all sub-agents working on Stratum architecture documentation. Every sub-agent MUST follow these rules when creating, validating, and merging taxonomy sub-graphs.

---

## 1. Taxonomy Overview

The Stratum taxonomy is an **executable Python graph** representing the complete system architecture.

### 1.1 File Layout

| File | Purpose |
|------|---------|
| `taxonomy/__init__.py` | Public exports |
| `taxonomy/core.py` | Core types: `TaxonomyGraph`, `TaxonomyNode`, `TaxonomyEdge`, `TaxonomySubGraph` + enums |
| `taxonomy/main.py` | `build_main_taxonomy()` — complete graph (158+ nodes, 264+ edges) |
| `taxonomy/taxonomy_catalog.md` | This document — sub-agent rules and reference |
| `taxonomy/subgraphs/` | Per-document sub-graph files (created by sub-agents) |

### 1.2 Core Types

| Python Type | Description |
|-------------|-------------|
| `TaxonomyNode` | Single architecture element (class, enum, pipeline, stage, config, adapter, ...) |
| `TaxonomyEdge` | Directed relation between two nodes (inherits, composes, depends_on, ...) |
| `TaxonomyGraph` | Main graph — stores nodes + edges; supports queries, validation, impact analysis, merging |
| `TaxonomySubGraph` | Per-document sub-graph that **bridges** back to main graph |

### 1.3 DomainType (Architecture Domains)

| Domain | Covers |
|--------|--------|
| `ENTITY` | Domain entities: FileSystemNode, Layer, Content, Registry, Embedding, ... |
| `LAYER` | Infrastructure layers: Persistence, Cache, Presentation, Artifacts |
| `CROSS_DOMAIN` | Cross-cutting concepts: Path Handling, Insights, Configuration, State Machine, ... |
| `PIPELINE` | Operational pipelines and their stages |
| `ENUM` | All enumeration types across the system |
| `PATTERN` | Architecture patterns: Abstract/Template, Adapter, Factory |
| `CONCEPT` | Abstract or meta concept |

### 1.4 NodeType (Element Kinds)

`CLASS`, `ABSTRACT_CLASS`, `ENUM`, `MIXIN`, `REGISTRY`, `COMPONENT`, `FACTORY`, `PIPELINE`, `STAGE`, `STAGE_CONTRACT`, `ADAPTER`, `CONFIG`, `MODEL`, `SCHEMA`, `PROPERTY`, `METHOD`, `MODULE`, `CONCEPT`

### 1.5 RelationType (Relationship Kinds)

| Type | Meaning |
|------|---------|
| `INHERITS` | Class inherits from parent |
| `COMPOSES` | Container has contained component |
| `DEPENDS_ON` | Component depends on another |
| `IMPLEMENTS` | Concrete implements abstract |
| `REGISTERS` | Registry registers entity |
| `FLOWS_TO` | Pipeline stage flows to next |
| `TRIGGERS` | Event triggers handler |
| `INVALIDATES` | Mutation invalidates cache |
| `CACHES` | Cache stores entity |
| `PERSISTS` | Adapter persists to storage |
| `SERIALIZES` | Serializer writes format |
| `USES` | Consumer uses element |
| `GROUPS` | Category groups items |
| `OWNED_BY` | Entity has owner |
| `CONTAINS` | Parent contains child |
| `CREATES` | Factory creates type |

### 1.6 Status (Completion Level)

| Status | Meaning |
|--------|---------|
| `DOCUMENTED` | Fully specified and documented |
| `PARTIAL` | Concept exists but documentation incomplete |
| `PLANNED` | Identified but not yet designed |
| `MISSING` | Should exist but absent |

---

## 2. Sub-Agent Workflow

Every sub-agent MUST follow this exact sequence:

```
Step 1: LOAD main taxonomy
Step 2: ANALYZE existing nodes relevant to your topic
Step 3: CREATE TaxonomySubGraph
Step 4: ADD nodes for new elements in your document
Step 5: BRIDGE your nodes to main taxonomy nodes
Step 6: VALIDATE coverage and references
Step 7: EXPORT sub-graph as Python file
Step 8: SUBMIT with validation proof
```

---

## 3. Sub-Graph Template (Mandatory)

Every sub-agent MUST create a Python file following this exact structure:

```python
"""
Stratum — Sub-Graph: <TOPIC_NAME>
==================================
Document: docs/<category>/<document_name>.md
Sub-Agent: <agent_name>
Date: <date>
"""

from taxonomy import (
    TaxonomySubGraph, TaxonomyNode,
    DomainType, NodeType, RelationType, Status,
)


def build_subgraph(parent_graph) -> TaxonomySubGraph:
    """Build the taxonomy sub-graph for this document."""
    sg = TaxonomySubGraph("<TOPIC_NAME>", parent_graph)

    # ── Nodes ──
    node_a = sg.add_node(TaxonomyNode(
        name="<ElementName>",
        node_type=NodeType.<TYPE>,
        domain=DomainType.<DOMAIN>,
        description="What this element does",
        source_file="docs/<category>/<document_name>.md",
        status=Status.DOCUMENTED,
        properties=["prop1", "prop2"],
        methods=["method1", "method2"],
        tags=["tag1", "tag2"],
    ))

    # ── Internal edges ──
    sg.edges.append(TaxonomyEdge(
        source_id=node_a.id,
        target_id=node_b.id,
        relation=RelationType.DEPENDS_ON,
    ))

    # ── Bridges to main taxonomy (MANDATORY) ──
    sg.bridge(node_a.id, "<MainNodeName>", RelationType.DEPENDS_ON)

    return sg
```

---

## 4. Bridge Rules (Non-Negotiable)

### 4.1 Every Node MUST Bridge

A sub-graph with **zero bridges** is **rejected**. Each new concept must link to at least one existing main node:

```python
# ✅ CORRECT
sg.bridge(my_node.id, "FileSystemRegistry", RelationType.DEPENDS_ON)

# ❌ WRONG — node is orphan
sg.add_node(TaxonomyNode(name="IsolatedThing", ...))
# No sg.bridge() call — REJECTED
```

### 4.2 Bridge Target MUST Exist

```python
target = parent_graph.get_node_by_name("TargetName")
assert target is not None, f"Bridge target 'TargetName' not found in main taxonomy"
```

### 4.3 Bridge Direction

| Sub-graph Node → Main Node | Use `RelationType` |
|----------------------------|-------------------|
| New component depends on existing | `DEPENDS_ON` |
| New adapter implements abstract | `IMPLEMENTS` |
| New subclass extends base | `INHERITS` |
| Pipeline stage is part of pipeline | `CONTAINS` (source = pipeline) |
| Event triggers handler | `TRIGGERS` |

### 4.4 Internal Edges Only Within Sub-Graph

Internal edges (`sg.edges.append(...)`) MUST only connect nodes that belong to **this sub-graph**. To connect to the main graph, use `sg.bridge()`.

---

## 5. Naming Conventions

| Kind | Convention | Example |
|------|-----------|---------|
| Class | PascalCase | `ErrorRecoveryManager` |
| Enum | PascalCase | `ErrorSeverity` |
| Method | snake_case | `handle_connection_error` |
| Pipeline | PascalCase + `Pipeline` | `RecoveryPipeline` |
| Stage | PascalCase (verb) | `ValidateRecoveryPlan` |
| Adapter | PascalCase + `Adapter` | `DiskErrorLogAdapter` |
| Config | PascalCase + `Config` | `RecoveryConfig` |
| Concept | PascalCase | `CircuitBreaker` |
| Registry | PascalCase + `Registry` | `ErrorPolicyRegistry` |

---

## 6. Validation Requirements

### 6.1 Pre-Submission Check

```python
# Load main taxonomy
from taxonomy.main import build_main_taxonomy
main = build_main_taxonomy()

# Build sub-graph
sg = build_subgraph(main)

# Validate
report = sg.coverage_check()
errors = sg.validate_references()
merge_errors = [
    f"Name collision: '{name}'" 
    for name in sg._name_index 
    if name in main._name_index
]

assert not report["validation_errors"], f"Bridge errors: {report['validation_errors']}"
assert not merge_errors, f"Name collisions: {merge_errors}"
assert report["bridges"] >= 1, "Must have at least one bridge"
```

### 6.2 Validation Checklist

| Check | How |
|-------|-----|
| Every node has `name` | `all(n.name for n in sg.nodes.values())` |
| Every node has `node_type` | `all(n.node_type for n in sg.nodes.values())` |
| Every node has `domain` | `all(n.domain for n in sg.nodes.values())` |
| Every node has `source_file` | `all(n.source_file for n in sg.nodes.values())` |
| No orphan nodes | `sg.validate_references()` |
| No name collisions | `name in main._name_index` |
| At least one bridge | `report["bridges"] >= 1` |

### 6.3 Validation Snippet to Copy-Paste Into Document

```python
# === TAXONOMY VALIDATION ===
import sys
sys.path.insert(0, ".")
from taxonomy.main import build_main_taxonomy
# (import your build_subgraph function here)

main = build_main_taxonomy()
sg = build_subgraph(main)
report = sg.coverage_check()
errors = sg.validate_references()

if errors:
    print("VALIDATION FAILED:", errors)
    sys.exit(1)
else:
    print(f"✅ Valid: {report['nodes']} nodes, {report['bridges']} bridges")

# Show coverage diff
main.merge_subgraph(sg)
print(f"Main taxonomy: {len(main.nodes)} nodes, {len(main.edges)} edges")
```

---

## 7. Merging Rules

### 7.1 Pre-Merge Validation

```python
def validate_merge(sg: TaxonomySubGraph, main: TaxonomyGraph) -> list[str]:
    errors = []
    errors.extend(sg.validate_references())
    for name in sg._name_index:
        if name in main._name_index:
            errors.append(f"Name collision: '{name}' already exists")
    for node in sg.nodes.values():
        if node.status == Status.MISSING:
            errors.append(f"Node '{node.name}' is MISSING — cannot merge")
    return errors
```

### 7.2 Merge Sequence

```python
errors = validate_merge(sg, main)
assert not errors, f"Merge blocked: {errors}"

main.merge_subgraph(sg)
main.validate()           # Full graph validation
main.coverage_report()    # Updated coverage statistics
```

### 7.3 Post-Merge Responsibilities

1. Run `main.validate()` → confirm zero errors
2. Run `main.coverage_report()` → log before/after
3. Update `docs/architecture.md` if new categories were added
4. Save updated sub-graph to `taxonomy/subgraphs/<name>.py`

---

## 8. Impact Analysis Protocol

**Always run impact analysis before modifying any existing main node:**

```python
target = main.get_node_by_name("CacheAdapter")
impact = main.impact_analysis(target.id)

print("Direct dependents:", [n.name for n in impact["direct_dependents"]])
print("Transitive dependents:", [n.name for n in impact["transitive_dependents"]])
print("Composed children:", [n.name for n in impact["composed_children"]])
```

**Rule**: If you modify a node, you MUST update ALL direct dependents' documentation or explicitly document why they are unaffected.

---

## 9. Sub-Graph File Naming

| Topic | File |
|-------|------|
| Error Handling & Recovery | `taxonomy/subgraphs/error_handling.py` |
| Concurrency Model | `taxonomy/subgraphs/concurrency_model.py` |
| Observability & Monitoring | `taxonomy/subgraphs/observability_monitoring.py` |
| Performance & Scaling | `taxonomy/subgraphs/performance_scaling.py` |
| Use Cases & User Journeys | `taxonomy/subgraphs/use_cases_user_journeys.py` |
| Testing Strategy | `taxonomy/subgraphs/testing_strategy.py` |
| Security Model | `taxonomy/subgraphs/security_model.py` |
| Versioning & Migration | `taxonomy/subgraphs/versioning_migration.py` |
| Configuration Management | `taxonomy/subgraphs/configuration_management.py` |
| Event & Notification System | `taxonomy/subgraphs/event_notification_system.py` |
| Ownership Modeling | `taxonomy/subgraphs/ownership_modeling.py` |
| System Architecture Dependency | `taxonomy/subgraphs/system_architecture_dependency_model.py` |

---

## 10. Rejection Criteria

| Mistake | Why Rejected |
|---------|-------------|
| No bridges | Nodes are isolated, not part of taxonomy |
| Bridge to non-existent target | Broken reference |
| Name collision in main | Duplicate breaks lookups |
| Missing `source_file` | Not traceable to any document |
| Missing `node_type` or `domain` | Cannot classify or filter |
| `Status.MISSING` on merge | Contradicts merge — use `PLANNED` instead |
| Wrong bridge direction | Misrepresents actual architecture relationship |
| No Python file | Sub-graph must be in Python, not just markdown |

---

## 11. Sub-Agent Instructions (Copy-Paste Into Each Task Prompt)

When assigning a sub-agent to write documentation, include this block:

---

> ## Instructions for Sub-Agent
>
> You are writing documentation for **Stratum** — a file system layered graph architecture.
>
> **Before writing**, load the taxonomy from `taxonomy/main.py` and study existing nodes in your domain using `main.nodes_by_domain(DomainType.X)`.
>
> **After writing**, create a taxonomic sub-graph in `taxonomy/subgraphs/<topic>.py` following the template in `taxonomy/taxonomy_catalog.md`.
>
> **Validate** that:
> 1. Every concept in your document has a `TaxonomyNode`
> 2. Every node has `name`, `node_type`, `domain`, `source_file`, `status`
> 3. Every node bridges to at least one main taxonomy node
> 4. `sg.validate_references()` returns empty
> 5. No name collisions with existing nodes
>
> **Return** your document + sub-graph Python file + validation output.

---

## 12. Quick Reference Card

### Available `DomainType`

`ENTITY` `LAYER` `CROSS_DOMAIN` `PIPELINE` `ENUM` `PATTERN` `CONCEPT`

### Available `NodeType`

`CLASS` `ABSTRACT_CLASS` `ENUM` `MIXIN` `REGISTRY` `COMPONENT` `FACTORY` `PIPELINE` `STAGE` `STAGE_CONTRACT` `ADAPTER` `CONFIG` `MODEL` `SCHEMA` `PROPERTY` `METHOD` `MODULE` `CONCEPT`

### Available `RelationType`

`INHERITS` `COMPOSES` `DEPENDS_ON` `IMPLEMENTS` `REGISTERS` `FLOWS_TO` `TRIGGERS` `INVALIDATES` `CACHES` `PERSISTS` `SERIALIZES` `USES` `GROUPS` `OWNED_BY` `CONTAINS` `CREATES`

### Available `Status`

`DOCUMENTED` `PARTIAL` `PLANNED` `MISSING`
