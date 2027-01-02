# Phase 9 Context — Zero-Friction UX & Automatic Agent Flow

**Phase:** 9 of 9 (Final UX phase)
**Date:** 2027-01-02
**Status:** Discussed & locked — ready for `/gsd-execute-phase 9`

## Phase Goal

Turn MACCS from a manual API/key workflow into an effortless team experience: pick a GitHub repo from a dropdown (auto-connecting webhooks & triggering indexing), connect any AI editor with either **1-click Copy Config** (editor tabs) or **lightweight MCP OAuth** (keeping existing `maccs_ak_` keys working), and ship ready-to-drop agent rules (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/maccs.mdc`) + server-side MCP `instructions` so agents automatically fetch context, check impact warnings, and save checkpoints.

## Locked Phase 9 Decisions

| Area | Decision | Detail |
|---|---|---|
| **Connect Editor** | **Both: 1-click Copy Config (tabs: Antigravity, Cursor, VS Code, Claude Code) + lightweight MCP OAuth metadata/flow** | Existing `Bearer maccs_ak_...` keys keep working unchanged. MCP OAuth advertises `/.well-known/oauth-protected-resource` and `/.well-known/oauth-authorization-server` plus a simple GitHub-backed authorize/token flow issuing a scoped `maccs_ak_` key behind the scenes (no new DB tables!). |
| **GitHub Repo Picker** | **Dropdown picker on `/` via `GET /api/v1/github/repos`** | Fetches repos from GitHub App installation (or user OAuth fallback); picking a repo registers it + auto-triggers indexing. Manual Connect Repository form remains as fallback. |
| **Automatic Agent Flow** | **Server-side MCP `instructions` + downloadable/copyable editor rule templates** | `FastMCP(..., instructions=...)` nudges every connected client; dashboard provides 1-click copy/download for `AGENTS.md`, `CLAUDE.md`, and `.cursor/rules/maccs.mdc` instructing agents to silently fetch context on start, check warnings before edits, and save checkpoints on wrap-up. |
