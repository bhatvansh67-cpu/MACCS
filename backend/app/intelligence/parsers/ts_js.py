"""Tree-sitter parser and static import resolver for TypeScript / JavaScript."""

import hashlib
import posixpath
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
from tree_sitter import Language, Node, Parser

from app.intelligence.snapshot import SnapshotBundle
from app.intelligence.tsconfig import TsConfigAliases, parse_tsconfig
from app.models.enums import EdgeType, EntityType

TS_JS_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".ts": ("typescript", "ts"),
    ".tsx": ("typescript", "tsx"),
    ".js": ("javascript", "js"),
    ".jsx": ("javascript", "js"),
    ".mjs": ("javascript", "js"),
    ".cjs": ("javascript", "js"),
}

_PROBE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_ESM_REMAP: dict[str, tuple[str, ...]] = {
    ".js": (".ts", ".tsx", ".js", ".jsx"),
    ".jsx": (".tsx", ".jsx", ".ts"),
    ".mjs": (".ts", ".mjs"),
    ".cjs": (".ts", ".cjs"),
}


@dataclass(frozen=True)
class ParsedEntity:
    stable_key: str
    entity_type: EntityType
    language: str
    file_path: str
    symbol_name: str | None
    start_line: int
    end_line: int
    signature: str | None
    metadata_json: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedEdge:
    source_key: str
    target_key: str
    edge_type: EdgeType
    evidence_source: str = "tree_sitter"
    confidence: float = 1.0


@dataclass(frozen=True)
class _RawImport:
    source_file: str
    specifier: str
    edge_type: EdgeType


@dataclass
class ParseResult:
    entities: list[ParsedEntity] = field(default_factory=list)
    edges: list[ParsedEdge] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)


def _build_languages() -> dict[str, Language]:
    return {
        "ts": Language(tsts.language_typescript()),
        "tsx": Language(tsts.language_tsx()),
        "js": Language(tsjs.language()),
    }


_LANGUAGES = _build_languages()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _collapse_ws(text: str, *, max_len: int = 500) -> str:
    return " ".join(text.split())[:max_len]


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _strip_quotes(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"', "`"):
        return raw[1:-1]
    return raw


def _first_line(node: Node, source: bytes, *, max_len: int = 200) -> str:
    text = _node_text(node, source).split("\n", 1)[0].strip()
    return text[:max_len]


def _declaration_signature(node: Node, source: bytes) -> str:
    """Return full declaration header (without function/class body) collapsed to one line."""
    kind = node.type
    if kind in ("interface_declaration", "type_alias_declaration"):
        return _collapse_ws(_node_text(node, source))
    if kind == "variable_declarator":
        val = node.child_by_field_name("value")
        if val is not None and val.type in ("arrow_function", "function_expression", "function"):
            body = val.child_by_field_name("body")
            if body is not None:
                return _collapse_ws(
                    source[node.start_byte : body.start_byte].decode("utf-8", errors="replace")
                )
        return _collapse_ws(_first_line(node, source, max_len=500))
    if kind in (
        "class_declaration",
        "abstract_class_declaration",
        "function_declaration",
        "method_definition",
    ):
        body = node.child_by_field_name("body")
        if body is not None:
            return _collapse_ws(
                source[node.start_byte : body.start_byte].decode("utf-8", errors="replace")
            )
    return _first_line(node, source)


def _extract_from_declaration(
    node: Node,
    source: bytes,
    *,
    file_path: str,
    language: str,
    exported: bool,
    entities: list[ParsedEntity],
    edges: list[ParsedEdge],
) -> None:
    file_key = f"file:{file_path}"
    kind = node.type

    def _add(
        entity_type: EntityType,
        stable_prefix: str,
        name: str,
        target: Node,
        sig: str | None = None,
    ) -> str:
        key = f"{stable_prefix}:{file_path}:{name}"
        entities.append(
            ParsedEntity(
                stable_key=key,
                entity_type=entity_type,
                language=language,
                file_path=file_path,
                symbol_name=name,
                start_line=target.start_point.row + 1,
                end_line=target.end_point.row + 1,
                signature=sig,
                metadata_json={
                    "exported": exported,
                    "content_sha256": _sha256_bytes(source[target.start_byte : target.end_byte]),
                },
            )
        )
        edges.append(ParsedEdge(source_key=file_key, target_key=key, edge_type=EdgeType.DEFINES))
        return key

    if kind in ("class_declaration", "abstract_class_declaration"):
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        class_name = _node_text(name_node, source)
        class_key = _add(
            EntityType.CLASS, "class", class_name, node, _declaration_signature(node, source)
        )
        body = node.child_by_field_name("body")
        if body is not None:
            for child in body.children:
                if child.type == "method_definition":
                    m_name_node = child.child_by_field_name("name")
                    if m_name_node is None:
                        continue
                    m_name = _node_text(m_name_node, source)
                    m_key = f"method:{file_path}:{class_name}.{m_name}"
                    entities.append(
                        ParsedEntity(
                            stable_key=m_key,
                            entity_type=EntityType.METHOD,
                            language=language,
                            file_path=file_path,
                            symbol_name=f"{class_name}.{m_name}",
                            start_line=child.start_point.row + 1,
                            end_line=child.end_point.row + 1,
                            signature=_declaration_signature(child, source),
                            metadata_json={
                                "class": class_name,
                                "content_sha256": _sha256_bytes(
                                    source[child.start_byte : child.end_byte]
                                ),
                            },
                        )
                    )
                    edges.append(
                        ParsedEdge(
                            source_key=class_key, target_key=m_key, edge_type=EdgeType.DEFINES
                        )
                    )
    elif kind == "interface_declaration":
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            _add(
                EntityType.INTERFACE,
                "interface",
                _node_text(name_node, source),
                node,
                _declaration_signature(node, source),
            )
    elif kind == "type_alias_declaration":
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            _add(
                EntityType.TYPE_ALIAS,
                "type",
                _node_text(name_node, source),
                node,
                _declaration_signature(node, source),
            )
    elif kind == "function_declaration":
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            _add(
                EntityType.FUNCTION,
                "function",
                _node_text(name_node, source),
                node,
                _declaration_signature(node, source),
            )
    elif exported and kind in ("lexical_declaration", "variable_declaration"):
        for child in node.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                val_node = child.child_by_field_name("value")
                if name_node is None:
                    continue
                name = _node_text(name_node, source)
                is_fn = val_node is not None and val_node.type in (
                    "arrow_function",
                    "function_expression",
                    "function",
                )
                _add(
                    EntityType.FUNCTION if is_fn else EntityType.EXPORT,
                    "function" if is_fn else "export",
                    name,
                    child,
                    _declaration_signature(child, source),
                )


def _walk_requires(node: Node, source: bytes, file_path: str, out: list[_RawImport]) -> None:
    if node.type == "call_expression":
        fn_node = node.child_by_field_name("function")
        args_node = node.child_by_field_name("arguments")
        if fn_node is not None and args_node is not None:
            if _node_text(fn_node, source) == "require":
                for arg in args_node.named_children:
                    if arg.type == "string":
                        out.append(
                            _RawImport(
                                source_file=file_path,
                                specifier=_strip_quotes(_node_text(arg, source)),
                                edge_type=EdgeType.IMPORTS,
                            )
                        )
                        break
    for child in node.children:
        _walk_requires(child, source, file_path, out)


def _probe_candidate(candidate: str, known_files: set[str]) -> str | None:
    normalized = posixpath.normpath(candidate).lstrip("./")
    if normalized.startswith(".."):
        return None
    if normalized in known_files:
        return normalized

    ext = PurePosixPath(normalized).suffix.lower()
    if ext in _ESM_REMAP:
        stem = normalized[: -len(ext)]
        for alt in _ESM_REMAP[ext]:
            if f"{stem}{alt}" in known_files:
                return f"{stem}{alt}"

    for probe_ext in _PROBE_EXTENSIONS:
        if f"{normalized}{probe_ext}" in known_files:
            return f"{normalized}{probe_ext}"

    for probe_ext in _PROBE_EXTENSIONS:
        idx = f"{normalized}/index{probe_ext}"
        if idx in known_files:
            return idx
    return None


def resolve_import(
    source_file: str,
    specifier: str,
    known_files: set[str],
    tsconfig: TsConfigAliases,
) -> tuple[str | None, bool]:
    """Return (resolved_file_path, is_external_package)."""
    if specifier.startswith("."):
        parent_dir = PurePosixPath(source_file).parent.as_posix()
        joined = specifier if parent_dir == "." else f"{parent_dir}/{specifier}"
        return _probe_candidate(joined, known_files), False

    for alias_candidate in tsconfig.expand(specifier):
        found = _probe_candidate(alias_candidate, known_files)
        if found is not None:
            return found, False

    return None, True


def parse_ts_js_file(
    rel_path: str,
    content: bytes,
    *,
    language_name: str,
    grammar_key: str,
) -> tuple[list[ParsedEntity], list[ParsedEdge], list[dict[str, str]]]:
    """Parse a single TS/JS file and return (entities, define_edges, raw_imports)."""
    parser = Parser(_LANGUAGES[grammar_key])
    tree = parser.parse(content)
    root = tree.root_node

    entities: list[ParsedEntity] = []
    edges: list[ParsedEdge] = []
    file_raw_imports: list[_RawImport] = []

    for child in root.children:
        if child.type == "import_statement":
            src_node = child.child_by_field_name("source")
            if src_node is not None:
                file_raw_imports.append(
                    _RawImport(
                        source_file=rel_path,
                        specifier=_strip_quotes(_node_text(src_node, content)),
                        edge_type=EdgeType.IMPORTS,
                    )
                )
        elif child.type == "export_statement":
            src_node = child.child_by_field_name("source")
            if src_node is not None:
                file_raw_imports.append(
                    _RawImport(
                        source_file=rel_path,
                        specifier=_strip_quotes(_node_text(src_node, content)),
                        edge_type=EdgeType.REEXPORTS,
                    )
                )
            decl = child.child_by_field_name("declaration")
            if decl is not None:
                _extract_from_declaration(
                    decl,
                    content,
                    file_path=rel_path,
                    language=language_name,
                    exported=True,
                    entities=entities,
                    edges=edges,
                )
        else:
            _extract_from_declaration(
                child,
                content,
                file_path=rel_path,
                language=language_name,
                exported=False,
                entities=entities,
                edges=edges,
            )

    _walk_requires(root, content, rel_path, file_raw_imports)

    raw_imports_meta = [
        {"specifier": imp.specifier, "edge_type": imp.edge_type.value} for imp in file_raw_imports
    ]
    line_count = content.count(b"\n") + (1 if content else 0)
    entities.insert(
        0,
        ParsedEntity(
            stable_key=f"file:{rel_path}",
            entity_type=EntityType.FILE,
            language=language_name,
            file_path=rel_path,
            symbol_name=PurePosixPath(rel_path).name,
            start_line=1,
            end_line=max(1, line_count),
            signature=None,
            metadata_json={
                "has_syntax_errors": root.has_error,
                "content_sha256": _sha256_bytes(content),
                "raw_imports": raw_imports_meta,
            },
        ),
    )
    return entities, edges, raw_imports_meta


def parse_ts_js_snapshot(bundle: SnapshotBundle) -> ParseResult:
    result = ParseResult()
    tsconfig_file = bundle.files.get("tsconfig.json")
    tsconfig = (
        parse_tsconfig(tsconfig_file.content.decode("utf-8", errors="ignore"))
        if tsconfig_file is not None
        else TsConfigAliases()
    )

    known_files = set(bundle.files.keys())
    languages_detected: Counter[str] = Counter()
    files_parsed = 0
    files_unsupported = 0
    raw_imports: list[_RawImport] = []

    for rel_path, snap in sorted(bundle.files.items()):
        ext = PurePosixPath(rel_path).suffix.lower()
        lang_info = TS_JS_EXTENSIONS.get(ext)
        if lang_info is None:
            files_unsupported += 1
            continue
        language_name, grammar_key = lang_info
        languages_detected[language_name] += 1
        files_parsed += 1

        file_entities, file_edges, file_imports = parse_ts_js_file(
            rel_path, snap.content, language_name=language_name, grammar_key=grammar_key
        )
        result.entities.extend(file_entities)
        result.edges.extend(file_edges)
        for imp_meta in file_imports:
            raw_imports.append(
                _RawImport(
                    source_file=rel_path,
                    specifier=imp_meta["specifier"],
                    edge_type=EdgeType(imp_meta["edge_type"]),
                )
            )

    unique_entities: dict[str, ParsedEntity] = {}
    for ent in result.entities:
        unique_entities.setdefault(ent.stable_key, ent)
    result.entities = list(unique_entities.values())

    unresolved_internal: list[dict[str, str]] = []
    external_packages: Counter[str] = Counter()
    seen_edges: set[tuple[str, str, EdgeType]] = {
        (e.source_key, e.target_key, e.edge_type) for e in result.edges
    }

    for imp in raw_imports:
        resolved, is_external = resolve_import(
            imp.source_file, imp.specifier, known_files, tsconfig
        )
        if resolved is not None:
            edge_key = (f"file:{imp.source_file}", f"file:{resolved}", imp.edge_type)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                result.edges.append(
                    ParsedEdge(
                        source_key=edge_key[0],
                        target_key=edge_key[1],
                        edge_type=imp.edge_type,
                    )
                )
        elif is_external:
            external_packages[imp.specifier] += 1
        else:
            unresolved_internal.append({"source": imp.source_file, "specifier": imp.specifier})

    result.coverage = {
        "languages_detected": dict(languages_detected),
        "files_parsed": files_parsed,
        "files_unsupported": files_unsupported,
        "skipped_counts": dict(bundle.skipped_counts),
        "skipped_samples": bundle.skipped_samples[:25],
        "entities_extracted": len(result.entities),
        "edges_extracted": len(result.edges),
        "unresolved_internal_count": len(unresolved_internal),
        "unresolved_internal_samples": unresolved_internal[:25],
        "external_imports_count": sum(external_packages.values()),
        "external_packages": sorted(external_packages.keys())[:50],
    }
    return result
