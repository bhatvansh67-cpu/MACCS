"""Stdio MCP entrypoint: python -m app.integrations.mcp.stdio.

Requires MACCS_API_KEY (and optional MACCS_API_URL, default http://localhost:8000).
"""

from app.integrations.mcp.server import build_mcp_server


def main() -> None:
    mcp = build_mcp_server()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
