from __future__ import annotations

import ast
import re
import sys
from abc import ABC, abstractmethod
from typing import Any

from adapters.parsers import ParsedArtifact


class ASTParseStrategy(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        ...


_STDLIB_MODULES: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", ()))


def _decorator_names(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    names: list[str] = []
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name):
            names.append(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.append(ast.unparse(dec))
        elif isinstance(dec, ast.Call):
            names.append(ast.unparse(dec.func))
    return names


class DocstringStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "DocstringStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts

        docstring = ast.get_docstring(tree)
        if docstring is not None and tree.body:
            first = tree.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, (ast.Str, ast.Constant)):
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=docstring,
                    artifact_type="docstring",
                    line_span=(first.lineno, first.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "docstring_type": "module",
                        "parent_name": "",
                    },
                ))

        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                ds = ast.get_docstring(node)
                if ds is not None:
                    ds_type = "class" if isinstance(node, ast.ClassDef) else "function"
                    first_stmt = next(
                        (s for s in node.body if isinstance(s, ast.Expr) and isinstance(s.value, (ast.Str, ast.Constant))),
                        None,
                    )
                    if first_stmt is not None:
                        artifacts.append(ParsedArtifact(
                            parser_name=self.name,
                            content=ds,
                            artifact_type="docstring",
                            line_span=(first_stmt.lineno, first_stmt.end_lineno),
                            metadata={
                                "source_path": source_path,
                                "docstring_type": ds_type,
                                "parent_name": node.name,
                            },
                        ))
        return artifacts


class ImportStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "ImportStrategy"

    @staticmethod
    def _categorize(module_name: str, is_relative: bool = False) -> str:
        if is_relative:
            return "local"
        root = module_name.split(".")[0]
        if root in _STDLIB_MODULES:
            return "stdlib"
        return "third_party"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, ast.Import):
                module_names = [alias.name for alias in child.names]
                category = self._categorize(module_names[0]) if module_names else "third_party"
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(child),
                    artifact_type="import",
                    line_span=(child.lineno, child.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "module_names": module_names,
                        "import_category": category,
                    },
                ))
            elif isinstance(child, ast.ImportFrom):
                module_names = [alias.name for alias in child.names]
                source_mod = child.module or ""
                is_relative = child.level > 0
                category = self._categorize(source_mod, is_relative) if source_mod or is_relative else "third_party"
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(child),
                    artifact_type="import",
                    line_span=(child.lineno, child.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "module_names": module_names,
                        "source_module": source_mod,
                        "import_category": category,
                    },
                ))
        return artifacts


class ClassStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "ClassStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, ast.ClassDef):
                docstring = ast.get_docstring(child) or ""
                method_names = [
                    m.name for m in ast.iter_child_nodes(child)
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                bases = []
                for base in child.bases:
                    if isinstance(base, ast.Name):
                        bases.append(base.id)
                    elif isinstance(base, ast.Attribute):
                        bases.append(ast.unparse(base))
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(child),
                    artifact_type="class",
                    line_span=(child.lineno, child.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "class_name": child.name,
                        "bases": bases,
                        "methods": method_names,
                        "decorators": _decorator_names(child),
                        "docstring": docstring,
                    },
                ))
        return artifacts


class FunctionStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "FunctionStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts

        class_method_ids: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        class_method_ids.add(id(child))

        for child in ast.iter_child_nodes(tree):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if id(child) in class_method_ids:
                    continue
                docstring = ast.get_docstring(child) or ""
                return_type = ast.unparse(child.returns) if child.returns else ""
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(child),
                    artifact_type="function",
                    line_span=(child.lineno, child.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "function_name": child.name,
                        "decorators": _decorator_names(child),
                        "return_type": return_type,
                        "params": _extract_params(child),
                        "docstring": docstring,
                    },
                ))
        return artifacts


class AssignmentStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "AssignmentStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        artifacts.append(ParsedArtifact(
                            parser_name=self.name,
                            content=ast.unparse(child),
                            artifact_type="assignment",
                            line_span=(child.lineno, child.end_lineno),
                            metadata={
                                "source_path": source_path,
                                "target": target.id,
                                "value": ast.unparse(child.value) if child.value else "",
                            },
                        ))
            elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(child),
                    artifact_type="assignment",
                    line_span=(child.lineno, child.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "target": child.target.id,
                        "annotation": ast.unparse(child.annotation) if child.annotation else "",
                        "value": ast.unparse(child.value) if child.value else "",
                    },
                ))
        return artifacts


def _extract_params(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict[str, str]]:
    params: list[dict[str, str]] = []
    for arg in node.args.args:
        p: dict[str, str] = {"name": arg.arg}
        if arg.annotation:
            p["annotation"] = ast.unparse(arg.annotation)
        params.append(p)
    if node.args.vararg:
        params.append({"name": f"*{node.args.vararg.arg}"})
    for kwarg in node.args.kwonlyargs:
        p: dict[str, str] = {"name": kwarg.arg}
        if kwarg.annotation:
            p["annotation"] = ast.unparse(kwarg.annotation)
        params.append(p)
    if node.args.kwarg:
        params.append({"name": f"**{node.args.kwarg.arg}"})
    return params


class PatternStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "PatternStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts

        # TODO/FIXME/HACK/XXX comments via regex on raw source
        todo_pat = re.compile(r"#\s*(TODO|FIXME|HACK|XXX|OPTIMIZE)\b")
        for lineno, line in enumerate(source.splitlines(), start=1):
            m = todo_pat.search(line)
            if m:
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=line.strip(),
                    artifact_type="pattern_todo",
                    line_span=(lineno, lineno),
                    metadata={
                        "source_path": source_path,
                        "pattern_kind": m.group(1).lower(),
                    },
                ))

        # # type: comments via regex
        type_pat = re.compile(r"#\s*type:\s*")
        for lineno, line in enumerate(source.splitlines(), start=1):
            if type_pat.search(line):
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=line.strip(),
                    artifact_type="pattern_type_comment",
                    line_span=(lineno, lineno),
                    metadata={"source_path": source_path},
                ))

        # Magic commands: __all__, __version__, etc. via AST
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name) and target.id.startswith("__") and target.id.endswith("__"):
                        artifacts.append(ParsedArtifact(
                            parser_name=self.name,
                            content=ast.unparse(child),
                            artifact_type="pattern_magic",
                            line_span=(child.lineno, child.end_lineno),
                            metadata={
                                "source_path": source_path,
                                "magic_name": target.id,
                            },
                        ))

        # Logging calls via AST walk
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "logger":
                    artifacts.append(ParsedArtifact(
                        parser_name=self.name,
                        content=ast.unparse(node),
                        artifact_type="pattern_logging",
                        line_span=(node.lineno, node.end_lineno),
                        metadata={
                            "source_path": source_path,
                            "log_level": func.attr,
                        },
                    ))

        return artifacts


class SymbolStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "SymbolStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts

        import symtable

        st = symtable.symtable(source, source_path or "<string>", "exec")

        def _walk_table(tbl: symtable.SymbolTable, parent_scope: str = "", depth: int = 0) -> None:
            scope_name = tbl.get_name()
            scope_type = _scope_type_name(tbl)
            symbols = tbl.get_symbols()

            artifacts.append(ParsedArtifact(
                parser_name=self.name,
                content=f"scope:{scope_name} type:{scope_type} symbols:{len(symbols)}",
                artifact_type="symbol_scope",
                line_span=(tbl.get_lineno(), tbl.get_lineno()),
                metadata={
                    "source_path": source_path,
                    "scope_name": scope_name,
                    "scope_type": scope_type,
                    "parent_scope": parent_scope,
                    "depth": depth,
                    "symbols": [s.get_name() for s in symbols],
                    "symbol_details": {
                        s.get_name(): {
                            "is_local": s.is_local(),
                            "is_global": s.is_global(),
                            "is_free": s.is_free(),
                            "is_assigned": s.is_assigned(),
                            "is_parameter": s.is_parameter(),
                        }
                        for s in symbols
                    },
                },
            ))

            for child_tbl in tbl.get_children():
                _walk_table(child_tbl, scope_name, depth + 1)

        _walk_table(st)

        return artifacts


def _scope_type_name(tbl: symtable.SymbolTable) -> str:
    raw = tbl.get_type()
    if raw == "class":
        return "class"
    if raw == "module":
        return "module"
    if tbl.is_nested():
        return "nested"
    return "function"


class ControlFlowStrategy(ASTParseStrategy):
    @property
    def name(self) -> str:
        return "ControlFlowStrategy"

    def extract(self, source: str, tree: ast.AST, source_path: str = "") -> list[ParsedArtifact]:
        artifacts: list[ParsedArtifact] = []
        if not isinstance(tree, ast.Module):
            return artifacts

        # Decorator chains on top-level functions and classes
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names = _decorator_names(child)
                if names:
                    artifacts.append(ParsedArtifact(
                        parser_name=self.name,
                        content=ast.unparse(child),
                        artifact_type="cf_decorator_chain",
                        line_span=(child.lineno, child.end_lineno),
                        metadata={
                            "source_path": source_path,
                            "target_name": child.name,
                            "target_kind": "function",
                            "decorators": names,
                        },
                    ))
            elif isinstance(child, ast.ClassDef):
                names = _decorator_names(child)
                if names:
                    artifacts.append(ParsedArtifact(
                        parser_name=self.name,
                        content=ast.unparse(child),
                        artifact_type="cf_decorator_chain",
                        line_span=(child.lineno, child.end_lineno),
                        metadata={
                            "source_path": source_path,
                            "target_name": child.name,
                            "target_kind": "class",
                            "decorators": names,
                        },
                    ))

        # Function call graph (which functions call which)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                callees: list[str] = []
                for child in ast.walk(node):
                    if isinstance(child, ast.Call):
                        if isinstance(child.func, ast.Name):
                            callees.append(child.func.id)
                        elif isinstance(child.func, ast.Attribute):
                            callees.append(ast.unparse(child.func))
                if callees:
                    artifacts.append(ParsedArtifact(
                        parser_name=self.name,
                        content=ast.unparse(node),
                        artifact_type="cf_call_graph",
                        line_span=(node.lineno, node.end_lineno),
                        metadata={
                            "source_path": source_path,
                            "function_name": node.name,
                            "callees": list(dict.fromkeys(callees)),
                        },
                    ))

        # Class inheritance hierarchy (MRO-level)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = []
                for base in node.bases:
                    if isinstance(base, ast.Name):
                        bases.append(base.id)
                    elif isinstance(base, ast.Attribute):
                        bases.append(ast.unparse(base))
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(node),
                    artifact_type="cf_inheritance",
                    line_span=(node.lineno, node.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "class_name": node.name,
                        "bases": bases,
                    },
                ))

        # Exception handling structure (try/except/finally nesting)
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                handlers: list[dict[str, str]] = []
                for handler in node.handlers:
                    exc_type = ast.unparse(handler.type) if handler.type else ""
                    exc_name = handler.name or ""
                    handlers.append({
                        "exception_type": exc_type,
                        "variable": exc_name,
                    })
                artifacts.append(ParsedArtifact(
                    parser_name=self.name,
                    content=ast.unparse(node),
                    artifact_type="cf_exception",
                    line_span=(node.lineno, node.end_lineno),
                    metadata={
                        "source_path": source_path,
                        "has_finally": len(node.finalbody) > 0,
                        "has_else": len(node.orelse) > 0,
                        "num_handlers": len(handlers),
                        "handlers": handlers,
                    },
                ))

        return artifacts
