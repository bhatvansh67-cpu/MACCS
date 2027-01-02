"use client";

import cytoscape from "cytoscape";
import { useCallback, useEffect, useRef, useState } from "react";
import { SubgraphNode, SubgraphResponse, apiFetch } from "@/lib/api";

export default function SubgraphExplorer({ repoId }: { repoId: string }) {
  const container = useRef<HTMLDivElement>(null);
  const [graph, setGraph] = useState<SubgraphResponse | null>(null);
  const [entityType, setEntityType] = useState("");
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [depth, setDepth] = useState(1);
  const [focus, setFocus] = useState<string | null>(null);
  const [selected, setSelected] = useState<SubgraphNode | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    const q = new URLSearchParams({ depth: String(depth), max_nodes: "300" });
    if (entityType) q.set("entity_type", entityType);
    if (onlyChanged) q.set("only_changed", "true");
    if (focus) q.set("focus_key", focus);
    try {
      setGraph(await apiFetch<SubgraphResponse>(`/api/v1/repositories/${repoId}/subgraph?${q}`));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load subgraph");
    } finally {
      setLoading(false);
    }
  }, [repoId, entityType, onlyChanged, depth, focus]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!container.current || !graph) return;
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    const cy = cytoscape({
      container: container.current,
      elements: [
        // Non-color encoding: label carries status text, border style differs per status.
        ...graph.nodes.map((n) => ({
          data: { id: n.id, label: `${n.label} [${n.status_label}]`, status: n.status_label },
        })),
        ...graph.edges.map((e) => ({
          data: { id: e.id, source: e.source, target: e.target, style: e.line_style },
        })),
      ],
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "font-size": 9,
            color: "#e2e8f0",
            "background-color": "#334155",
            "border-width": 2,
            "border-color": "#94a3b8",
          },
        },
        { selector: 'node[status = "changed"]', style: { "border-style": "double", "border-width": 4 } },
        { selector: 'node[status = "high_impact"]', style: { "border-style": "dashed", "border-width": 4 } },
        { selector: 'node[status = "warning_impact"]', style: { "border-style": "dotted", "border-width": 3 } },
        {
          selector: "edge",
          style: { width: 1.5, "line-color": "#64748b", "target-arrow-color": "#64748b", "target-arrow-shape": "triangle", "curve-style": "bezier" },
        },
        { selector: 'edge[style = "dashed"]', style: { "line-style": "dashed" } },
      ],
      layout: { name: "cose", animate: false },
    });
    cy.on("tap", "node", (ev) => setSelected(byId.get(ev.target.id()) ?? null));
    return () => cy.destroy();
  }, [graph]);

  return (
    <section aria-labelledby="graph-heading" className="space-y-3">
      <h2 id="graph-heading" className="text-lg font-medium text-white">
        Dependency Subgraph
      </h2>
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
        <label>
          Entity type{" "}
          <select
            value={entityType}
            onChange={(e) => setEntityType(e.target.value)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1"
          >
            <option value="">all</option>
            {["file", "function", "class", "method", "interface", "type_alias"].map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Depth{" "}
          <select
            value={depth}
            onChange={(e) => setDepth(Number(e.target.value))}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1"
          >
            {[1, 2, 3].map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={onlyChanged} onChange={(e) => setOnlyChanged(e.target.checked)} />
          Only changed
        </label>
        {focus && (
          <button
            type="button"
            onClick={() => setFocus(null)}
            className="rounded border border-slate-700 px-2 py-1 hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Clear focus
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-xs text-rose-300">
          {error}
        </p>
      )}
      {graph && (
        <p role="status" className="text-xs text-slate-400">
          Showing {graph.nodes.length} of {graph.total_entities} entities
          {graph.truncated ? " (truncated — narrow filters or focus a node)" : ""}. Dashed edges = re-exports.
        </p>
      )}
      <div className="relative h-96 w-full rounded-lg border border-slate-800 bg-slate-950">
        <div
          ref={container}
          role="img"
          aria-label="Dependency subgraph canvas"
          className="h-full w-full"
        />
        {loading && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-slate-950/60 text-xs text-slate-300">
            Loading graph...
          </div>
        )}
        {!loading && graph && graph.nodes.length === 0 && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-xs text-slate-400">
            No indexed nodes match the current filters.
          </div>
        )}
      </div>
      {selected && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs text-slate-300">
          <p className="font-mono text-white">{selected.id}</p>
          <p>
            status: {selected.status_label} · contexts: {selected.context_count} · tasks:{" "}
            {selected.task_ids.join(", ") || "—"}
          </p>
          <button
            type="button"
            onClick={() => setFocus(selected.id)}
            className="mt-2 rounded border border-sky-700 px-2 py-1 text-sky-200 hover:bg-sky-950 focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Expand neighborhood
          </button>
        </div>
      )}
      {graph && (
        <details className="text-xs text-slate-300">
          <summary className="cursor-pointer">Keyboard-accessible node list ({graph.nodes.length})</summary>
          <ul className="mt-2 max-h-56 space-y-1 overflow-auto">
            {graph.nodes.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => setSelected(n)}
                  className="w-full rounded px-2 py-1 text-left hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-300"
                >
                  {n.label} — {n.status_label}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
