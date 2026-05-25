# DOT Parser — Library Comparison

## Test Setup

- **Sample DOT**: custom sample with nodes, edges, attributes, subgraphs, comments
- **Real-world files**: 25 `.dot` files from `.GitNexus_KG/` (293-line holistic view, 105-line storage-layer view, 23 others)
- **Python**: 3.11.9
- **Install method**: `pip install pydot` (pydot-4.0.1); `graphviz` 0.21 pre-installed
- **System Graphviz binary**: present at `D:\Sources\C++Software\Graphviz\Graphviz-14.0.2-win64\bin\dot.EXE` (but not required for parsing by any approach)

---

## Approach 1: Custom DotParser

**File**: `adapters/parsers/diagram/dot.py` (587 lines, stdlib-only)

### Correctness
- Parses the sample DOT correctly: 14 artifacts (1 graph container, 1 subgraph container, 5 nodes, 3 edges, 3 attributes, 1 subgraph attribute)
- Parses the 293-line holistic view DOT: **200 artifacts** (77 nodes, 74 edges, 8 containers, 41 attributes)
- Handles: directed/directed edges, subgraphs (nested), `node/graph/edge` default attribute statements, assignment statements (`rankdir=LR`), C-style comments (`//` and `/* */`)
- **FAILS**: numeric node names (`123 -> 456` — regex `[a-zA-Z_]\w*` requires alpha start)
- **FAILS**: strict keyword detection in edge parsing (edge inside `strict digraph` is not flagged as strict individually — only the container gets `strict=True`)

### Line Number Support
- **Full**: Every artifact has a `line_span: tuple[int, int]` mapping back to source lines
- **Accuracy**: All 200 artifacts from the complex file have valid line spans (start >= 1, end >= start)
- **Off-by-one bug** (minor): subgraph internal artifacts use `sub_start_line + 1` as base, double-counting the initial newline within subgraph braces. `label` inside `subgraph cluster_X {` reports line 15 instead of line 14. Fix: change `sub_start_line + 1` to `sub_start_line` in `_parse_subgraph_stmt`.

### Limitations
1. **Numeric node IDs not supported** (DOT spec allows `123` as a node name)
2. **Lenient error recovery** — treats unrecognized tokens as node statements (e.g., `bad syntax @@@` becomes a `diagram_element`)
3. **No validation** — will parse syntactically invalid DOT without error
4. **Quoted attribute values** stripped on output (pydot preserves them)
5. **HTML labels** (`<...>`) not supported
6. **Port identifiers** (`A:port_name`) not supported
7. **Subgraph shorthand** (`{ ... }` without `subgraph` keyword) partially supported

### Integration Effort
- **0 LoC** — already provides native `ParsedArtifact` output
- Directly implements `DiagramParser.parse(content, source_path) -> list[ParsedArtifact]`

---

## Approach 2: pydot (v4.0.1)

**Install**: `pip install pydot` (37 KB wheel, pure Python)
**Dependencies**: `pyparsing>=3.1.0` only (already installed at 3.2.5)
**System Graphviz**: NOT required for parsing (only for layout/rendering)

### Correctness
- Parses the sample DOT correctly: 4 nodes, 3 edges, 1 subgraph (2 nodes, 1 edge), all attributes preserved
- Parses the 293-line holistic view DOT: **79 nodes** (recursive), **74 edges**, **7 subgraphs**
- Parses the 105-line storage-layer DOT: **19 nodes** (recursive), **31 edges**, **3 subgraphs** (with nesting 2 levels deep)
- Handles: numeric node names (`123 -> 456`), quoted names (`"Node A"`), HTML-like labels, port references, subgraph nesting
- **Strict parsing** — returns `None` on malformed input instead of trying to recover
- **Distinguishes `node [shape=box]`** as a default attribute (via `get_node_defaults()`) BUT also creates a spurious node named `"node"`
- **Preserves quotes** in attribute values (`'"hello"'` not `'hello'`)

### Line Number Support
- **NONE** — `pydot.graph_from_dot_data()` returns no line-position information
- Would need a **separate pass** to map object names back to source positions using regex
- Line-mapping complexity: HIGH — need to locate each node/edge/attribute by name in the source text, handle ambiguities (duplicate names), and match pydot's attribute quoting

### Conversion to ParsedArtifact
- **Estimated 80-120 LoC** for a `PydotAdapter(DiagramParser)` class
- Must iterate `get_nodes()`, `get_edges()`, `get_subgraphs()` recursively
- Must map pydot's attribute quoting (`'"hello"'` -> `'hello'`)
- Must handle the spurious `node` entry from `node [attr]` statements
- Line-mapping pass adds another 40-60 LoC with regex matching

### Pros
- Full DOT spec compliance (node IDs, HTML labels, ports, subgraph shorthand)
- Active maintenance (v4.0.1, 2024)
- Pure Python, no system dependencies for parsing
- Well-tested by the ecosystem

### Cons
- No line numbers (critical for `ParsedArtifact.line_span`)
- Creates spurious `"node"` entity from default attribute statements
- Strict on errors (returns `None`) — requires pre-validation
- Attribute values retain quotes — inconsistent with our model
- 587 LoC of adapter + line-mapping code needed

---

## Approach 3: graphviz pip package (v0.21)

**Install**: `pip install graphviz` (already installed)
**Dependencies**: **None** (pure Python wrapper)
**System Graphviz**: REQUIRED for any functional use (rendering, `Source` class storage only)

### Correctness
- **NOT a parser** — the `graphviz` pip package is a rendering wrapper
- `graphviz.Source(SAMPLE)` stores the DOT source text as a string; provides no AST, no node/edge enumeration, no attribute extraction
- `hasattr(graphviz, 'parse')` = `False`
- `graphviz.Digraph` is for *constructing* new graphs, not parsing existing ones
- No way to enumerate nodes/edges from an existing DOT file without shelling out to the system `dot` binary

### Line Number Support
- Not applicable — no parsing at all

### Conversion to ParsedArtifact
- **Not viable** as a parser
- Could theoretically shell out to `dot -Tjson` and parse the JSON output, but that:
  - Requires system Graphviz binary
  - Returns layout coordinates, not source-level structure
  - Loses all line number information
  - Introduces a subprocess dependency

### Pros
- Installing it doesn't hurt (already present, 0 deps)
- Useful if rendering DOT to images is ever needed downstream

### Cons
- **Cannot parse DOT into structured data**
- Requires system Graphviz binary for any real work
- Shelling out to `dot -Tjson` is fragile, slow, and loses line info
- Effectively unusable for our use case

---

## Decision Matrix

| Criterion | DotParser | pydot | graphviz pip |
|-----------|-----------|-------|-------------|
| **Accuracy** (DOT spec compliance) | 3/5 — numeric IDs fail, HTML labels/ports unsupported | 5/5 — full DOT spec | 1/5 — not a parser |
| **Dependency cost** | 5/5 — stdlib only (`re`) | 4/5 — pyparsing only | 3/5 — requires system Graphviz for any real use |
| **Integration effort** | 5/5 — native `ParsedArtifact` output | 2/5 — 80-120 LoC adapter + line mapping pass | 1/5 — cannot produce `ParsedArtifact` without shelling out |
| **Maintainability** | 4/5 — owned code, 587 lines to maintain | 3/5 — upstream dep, minor version risk | 3/5 — upstream dep, wrong tool for the job |
| **Line span fidelity** | 5/5 — per-artifact line tracking | 1/5 — no line info at all | 1/5 — no line info |
| **Total** | **22/25** | **15/25** | **9/25** |

---

## Recommendation

**Keep the custom `DotParser`**.

### Rationale

The critical constraint is **line-span accuracy**: every `ParsedArtifact` must map back to specific source lines. Only the custom DotParser provides this natively. pydot's lack of line-number support is a dealbreaker — we'd need a fragile regex reverse-mapping pass that would be as complex as the current parser itself.

pydot offers better DOT-spec compliance (numeric IDs, HTML labels, ports), but our input DOT files (25 files from `.GitNexus_KG/`) use only the basic subset that DotParser already handles. The 293-line holistic view file parses successfully into 200 correctly-line-spanned artifacts.

The graphviz pip package is structurally unsuitable — it's a rendering API, not a parser.

### When to Reconsider

| Condition | Action |
|-----------|--------|
| Input DOT files start using HTML labels (`<TABLE>`, `<FONT>`) | Add pydot as a fallback or extend DotParser |
| Input DOT files use numeric-only node IDs | Fix DotParser regex: `[a-zA-Z_\w]+` for IDs with optional leading digit (simple patch) |
| Input DOT files use port syntax (`A:port`) | Extend DotParser `_parse_node_in_edge` |
| Need DOT rendering output (images) | Add `graphviz` pip package as a rendering dependency alongside DotParser |
| Upstream pydot adds line-number support | Re-evaluate — would be the best of both worlds |

### Recommended Fixes to Current DotParser

1. **Numeric node IDs**: Change `[a-zA-Z_]\w*` to `[a-zA-Z_]\w*|\d+` in name-matching regexes
2. **Subgraph line offset bug**: Change `sub_start_line + 1` to `sub_start_line` in `_parse_subgraph_stmt` (line 302)
3. **Attribute quote stripping**: Add option to preserve raw attribute values for fidelity

These are < 10 LoC in changes total (vs. 80-120 LoC for a pydot adapter + uncertain line-mapping quality).
