"""Export FastAPI OpenAPI schema to contracts/openapi/openapi.json."""

import json
from pathlib import Path

from app.main import create_app


def export_openapi(output_path: Path | None = None) -> Path:
    target = (
        output_path
        or Path(__file__).resolve().parents[3] / "contracts" / "openapi" / "openapi.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    schema = create_app().openapi()
    target.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    path = export_openapi()
    print(f"Exported OpenAPI schema to {path}")
