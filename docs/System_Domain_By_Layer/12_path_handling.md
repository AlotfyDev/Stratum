# Cross-Platform Path Handling & Relative Path Computation

## Cross-Platform Path Handling

- `AbsolutePath` (NodeType.PATH) stores the OS-native absolute path string
- Each `FileSystemNode` links to its `AbsolutePath` via `ASSOCIATED_WITH` relationship
- Convert to `PurePath` for computation
- `cross_platform_path(platform: OSPlatform)` renders for any target OS
- `PureWindowsPath` / `PurePosixPath` for conversion

## Relative Path Computation

### Core Operations:
1. **From StartingPoint**: `node.relative_to(starting_point)` — resolves via linked `AbsolutePath`
2. **Between Any Two Nodes**: `node_a.compute_relative_between(node_b)` — resolves via linked `AbsolutePath`
3. **From Absolute Path**: `starting_point.resolve_relative(absolute_path)` — directly resolves a string

All operations use absolute paths as ground truth (stored in `AbsolutePath` nodes), computed via `pathlib.PurePath.relative_to()`.
