from pathlib import Path

from app.intelligence.parsers.ts_js import parse_ts_js_snapshot
from app.intelligence.snapshot import load_directory_snapshot
from app.models.enums import EdgeType, EntityType

FIXTURE_REPO = Path(__file__).parent / "fixtures" / "sample_ts_repo"


def test_ts_js_parser_extracts_entities_aliases_and_esm_imports() -> None:
    bundle = load_directory_snapshot(FIXTURE_REPO)
    result = parse_ts_js_snapshot(bundle)

    keys = {e.stable_key: e for e in result.entities}
    assert "file:src/auth/service.ts" in keys
    assert keys["interface:src/auth/service.ts:SessionUser"].entity_type == EntityType.INTERFACE
    assert keys["type:src/auth/service.ts:AuthState"].entity_type == EntityType.TYPE_ALIAS
    assert keys["class:src/auth/service.ts:AuthService"].entity_type == EntityType.CLASS
    assert keys["method:src/auth/service.ts:AuthService.getStatus"].entity_type == EntityType.METHOD
    assert (
        keys["function:src/dashboard/StatusBanner.tsx:StatusBanner"].entity_type
        == EntityType.FUNCTION
    )
    assert keys["function:src/utils/format.js:formatLabel"].entity_type == EntityType.FUNCTION

    edge_set = {(e.source_key, e.target_key, e.edge_type) for e in result.edges}
    # ESM .js -> .ts re-export in barrel file
    assert (
        "file:src/auth/index.ts",
        "file:src/auth/service.ts",
        EdgeType.REEXPORTS,
    ) in edge_set
    # tsconfig.json "@/*" -> "src/*" alias + directory index.ts resolution
    assert (
        "file:src/dashboard/StatusBanner.tsx",
        "file:src/auth/index.ts",
        EdgeType.IMPORTS,
    ) in edge_set
    # Relative extensionless JS import
    assert (
        "file:src/dashboard/StatusBanner.tsx",
        "file:src/utils/format.js",
        EdgeType.IMPORTS,
    ) in edge_set
    # CommonJS require()
    assert (
        "file:src/utils/legacy.cjs",
        "file:src/utils/format.js",
        EdgeType.IMPORTS,
    ) in edge_set
    # Class -> method DEFINES edge
    assert (
        "class:src/auth/service.ts:AuthService",
        "method:src/auth/service.ts:AuthService.getStatus",
        EdgeType.DEFINES,
    ) in edge_set

    cov = result.coverage
    assert cov["files_parsed"] == 6
    assert "react" in cov["external_packages"]
    assert cov["unresolved_internal_count"] == 1
    assert cov["unresolved_internal_samples"][0]["specifier"] == "./does-not-exist"
