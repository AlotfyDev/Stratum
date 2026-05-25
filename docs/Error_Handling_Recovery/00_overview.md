<!-- Derived from: error_handling_recovery.md -->
# Error Handling & Recovery — Overview

Errors in a file system layered graph come from **multiple sources** (filesystem, network, memory, model, config) and at **multiple severity levels**. Rather than ad-hoc try/except blocks scattered through the codebase, the system defines a **unified error taxonomy** with **typed recovery strategies** and a **structured recovery pipeline**.

The Error Handling system is built on:
1. **Enum-based Taxonomy** — severity, category, source, fail-mode
2. **Abstract RecoveryStrategy** — template for all recovery logic
3. **Concrete Strategies** — retry, circuit breaker, fallback, graceful degradation
4. **RecoveryPipeline** — detect → classify → select → execute → verify → log
5. **State Recovery** — corruption detection, auto-repair, snapshot rollback, partial scan recovery
6. **Error Registry** — central tracking of errors, recovery attempts, and outcomes
7. **Edge Case Handlers** — per-scenario concrete strategies for known failure modes
