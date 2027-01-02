"use client";

import cytoscape, { Core } from "cytoscape";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SubgraphNode, SubgraphResponse, apiFetch } from "@/lib/api";

export default function SubgraphExplorer({
  repoId,
  onOpenContext,
}: {
  repoId: string;
  onOpenContext?: (query: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const [graph, setGraph] = useState<SubgraphResponse | null>(null);
  const [entityType, setEntityType] = useState("");
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [depth, setDepth] = useState(1);
  const [focus, setFocus] = useState<string | null>(null);
  const [search, setSearch] = useState("");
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

  const visibleNodes = useMemo(() => {
    if (!graph) return [];
    const term = search.trim().toLowerCase();
    if (!term) return graph.nodes;
    return graph.nodes.filter(
      (n) =>
        n.label.toLowerCase().includes(term) ||
        n.file_path.toLowerCase().includes(term) ||
        n.id.toLowerCase().includes(term)
    );
  }, [graph, search]);

  const connectedEdges = useMemo(() => {
    if (!graph || !selected) return { incoming: [], outgoing: [] };
    return {
      incoming: graph.edges.filter((e) => e.target === selected.id),
      outgoing: graph.edges.filter((e) => e.source === selected.id),
    };
  }, [graph, selected]);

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
            "font-size": 10,
            color: "#e2e8f0",
            "background-color": "#1e293b",
            "border-width": 2,
            "border-color": "#64748b",
            "text-outline-width": 2,
            "text-outline-color": "#06090f",
          },
        },
        {
          selector: 'node[status = "changed"]',
          style: { "border-style": "double", "border-width": 4, "border-color": "#38bdf8" },
        },
        {
          selector: 'node[status = "high_impact"]',
          style: { "border-style": "dashed", "border-width": 4, "border-color": "#fb7185" },
        },
        {
          selector: 'node[status = "warning_impact"]',
          style: { "border-style": "dotted", "border-width": 3, "border-color": "#fbbf24" },
        },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "line-color": "#475569",
            "target-arrow-color": "#64748b",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        { selector: 'edge[style = "dashed"]', style: { "line-style": "dashed" } },
      ],
      layout: { name: "cose", animate: false },
    });
    cy.on("tap", "node", (ev) => setSelected(byId.get(ev.target.id()) ?? null));
    cyRef.current = cy;
    return () => {
      cyRef.current = null;
      cy.destroy();
    };
  }, [graph]);

  // Filter visibility in place so search typing never re-runs the layout or resets zoom.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !graph) return;
    const allowed = new Set(visibleNodes.map((n) => n.id));
    cy.batch(() => {
      cy.nodes().forEach((n) => {
        n.style("display", allowed.has(n.id()) ? "element" : "none");
      });
      cy.edges().forEach((e) => {
        const show = allowed.has(e.source().id()) && allowed.has(e.target().id());
        e.style("display", show ? "element" : "none");
      });
    });
  }, [graph, visibleNodes]);

  function handleFitView() {
    if (cyRef.current) {
      cyRef.current.resize();
      cyRef.current.fit(undefined, 32);
    }
  }

  return (
    <section aria-labelledby="graph-heading" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="graph-heading" className="text-lg font-semibold text-white">
          Dependency Subgraph
        </h2>
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
          <input
            aria-label="Filter graph nodes"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search file or symbol..."
            className="rounded-md border border-slate-800 bg-[#0f1623] px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400"
          />
          <label className="flex items-center gap-1.5">
            <span className="text-slate-400">Type</span>
            <select
              value={entityType}
              onChange={(e) => setEntityType(e.target.value)}
              className="rounded-md border border-slate-800 bg-[#0f1623] px-2 py-1.5 text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400"
            >
              <option value="">all</option>
              {["file", "function", "class", "method", "interface", "type_alias"].map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-1.5">
            <span className="text-slate-400">Depth</span>
            <select
              value={depth}
              onChange={(e) => setDepth(Number(e.target.value))}
              className="rounded-md border border-slate-800 bg-[#0f1623] px-2 py-1.5 text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-400"
            >
              {[1, 2, 3].map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
          <label className="flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-800 bg-[#0f1623] px-2.5 py-1.5">
            <input
              type="checkbox"
              checked={onlyChanged}
              onChange={(e) => setOnlyChanged(e.target.checked)}
              className="accent-sky-400"
            />
            Changed only
          </label>
          <button
            type="button"
            onClick={handleFitView}
            className="rounded-md border border-slate-700 bg-[#0f1623] px-2.5 py-1.5 font-medium text-slate-200 hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Fit view
          </button>
          {focus && (
            <button
              type="button"
              onClick={() => setFocus(null)}
              className="rounded-md border border-sky-500/40 bg-sky-500/10 px-2.5 py-1.5 text-sky-300 hover:bg-sky-500/20 focus:outline-none focus:ring-2 focus:ring-sky-400"
            >
              Clear focus
            </button>
          )}
        </div>
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
          {error}
        </p>
      )}
      {graph && (
        <p role="status" className="text-xs text-slate-400">
          Showing {visibleNodes.length} of {graph.total_entities} entities
          {graph.truncated ? " (truncated — narrow filters or focus a node)" : ""}.
          Double border = changed · dashed = high impact · dotted = warning · dashed edge = re-export.
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="relative h-[440px] w-full rounded-xl border border-slate-800 bg-[#06090f]">
          <div
            ref={container}
            role="img"
            aria-label="Dependency subgraph canvas"
            className="h-full w-full"
          />
          {loading && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-[#06090f]/70 text-xs text-slate-300">
              Loading graph...
            </div>
          )}
          {!loading && graph && visibleNodes.length === 0 && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-xs text-slate-400">
              No indexed nodes match the current filters.
            </div>
          )}
        </div>

        <aside
          aria-label="Node inspector"
          className="flex flex-col justify-between rounded-xl border border-slate-800 bg-[#0f1623] p-4 text-xs text-slate-300"
        >
          {selected ? (
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">
                    {selected.entity_type}
                  </p>
                  <p className="mt-0.5 break-all font-mono text-sm font-semibold text-white">
                    {selected.label}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  aria-label="Close inspector"
                  className="rounded px-1.5 py-0.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  ×
                </button>
              </div>
              <p className="break-all font-mono text-[11px] text-slate-400">{selected.id}</p>
              <dl className="grid grid-cols-2 gap-2 rounded-lg border border-slate-800/80 bg-[#090d14] p-2.5">
                <div>
                  <dt className="text-slate-400">Status</dt>
                  <dd className="font-medium text-slate-200">status: {selected.status_label}</dd>
                </div>
                <div>
                  <dt className="text-slate-400">Contexts</dt>
                  <dd className="font-medium text-slate-200">{selected.context_count}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-400">Active tasks</dt>
                  <dd className="font-mono text-slate-200">
                    {selected.task_ids.join(", ") || "—"}
                  </dd>
                </div>
              </dl>
              <div className="space-y-1">
                <p className="font-medium text-slate-400">
                  Edges ({connectedEdges.incoming.length} in · {connectedEdges.outgoing.length} out)
                </p>
                <p className="text-[11px] text-slate-400">
                  {connectedEdges.incoming.length + connectedEdges.outgoing.length === 0
                    ? "No edges in current viewport."
                    : "Click Expand neighborhood to traverse deeper."}
                </p>
              </div>
              <div className="flex flex-col gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setFocus(selected.id)}
                  className="w-full rounded-md bg-sky-400 px-3 py-1.5 text-xs font-semibold text-[#090d14] hover:bg-sky-300 focus:outline-none focus:ring-2 focus:ring-sky-300"
                >
                  Expand neighborhood
                </button>
                {onOpenContext && (
                  <button
                    type="button"
                    onClick={() => onOpenContext(selected.file_path)}
                    className="w-full rounded-md border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-400"
                  >
                    Open linked context
                  </button>
                )}
              </div>
            </div>
          ) : (
            <div className="flex h-full flex-col items-center justify-center py-8 text-center text-slate-400">
              <p className="font-medium text-slate-200">Select a node</p>
              <p className="mt-1 text-xs">
                Click any node in the graph or choose one from the keyboard list below to inspect its status, tasks, and edges.
              </p>
            </div>
          )}
        </aside>
      </div>

      {graph && (
        <details className="rounded-xl border border-slate-800 bg-[#0f1623] p-3 text-xs text-slate-300">
          <summary className="cursor-pointer font-medium text-slate-200">
            Keyboard-accessible node list ({visibleNodes.length})
          </summary>
          <ul className="mt-2 max-h-56 space-y-1 overflow-auto">
            {visibleNodes.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => setSelected(n)}
                  className="w-full rounded-md px-2 py-1.5 text-left hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-300"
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
