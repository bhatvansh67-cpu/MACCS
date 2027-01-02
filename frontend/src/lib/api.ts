export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(
  /\/$/,
  ""
);

export interface Actor {
  kind: string;
  user_id?: string | null;
  username?: string | null;
  display_name?: string | null;
  organizations: { organization_id: string; name: string; slug: string; role: string }[];
}

export interface Repository {
  id: string;
  organization_id: string;
  owner: string;
  name: string;
  full_name: string;
  default_branch: string;
  visibility: string;
  last_indexed_commit: string | null;
  index_status: string;
  index_coverage: Record<string, unknown>;
}

export interface Branch {
  id: string;
  name: string;
  latest_commit_sha: string | null;
  last_indexed_commit_sha: string | null;
  sync_status: string;
}

export interface ContextItem {
  id: string;
  title: string;
  content: string;
  context_type: string;
  verification_status: string;
  freshness_status: string;
  source_type: string;
  source_reference: string;
  scope?: string;
  supersedes_id?: string | null;
  decision_rationale?: string | null;
  valid_from_commit: string | null;
  invalidated_by_commit?: string | null;
  created_at: string;
}

export interface AgentItem {
  id: string;
  organization_id: string;
  name: string;
  client_type: string;
  is_active: boolean;
}

export interface AgentKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  last_used_at: string | null;
  revoked_at: string | null;
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "never";
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return iso;
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "just now";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

export interface ImpactWarning {
  id: string;
  repository_id: string;
  change_set_id: string;
  commit_sha: string;
  affected_entity_id: string;
  affected_stable_key: string;
  file_path: string;
  symbol_name: string | null;
  entity_type: string;
  severity: string;
  evidence_path: string[];
  impacted_task_ids: string[];
  impacted_agent_ids: string[];
  impacted_context_ids: string[];
  acknowledged: boolean;
  acknowledged_at: string | null;
}

export interface ImpactListResponse {
  repository_id: string;
  branch: string;
  commit_sha: string | null;
  items: ImpactWarning[];
  total: number;
  untrusted_data: boolean;
  trust_notice: string;
}

export interface ActivityResponse {
  recent_contexts: {
    id: string;
    title: string;
    context_type: string;
    verification_status: string;
    created_at: string;
  }[];
  recent_checkpoints: {
    id: string;
    task_id: string;
    task_title: string;
    working_tree_dirty: boolean;
    checkpoint_status: string;
    created_at: string;
  }[];
}

export interface SubgraphNode {
  id: string;
  label: string;
  entity_type: string;
  file_path: string;
  changed: boolean;
  impact_severity: string | null;
  task_ids: string[];
  context_count: number;
  status_label: "changed" | "high_impact" | "warning_impact" | "unchanged";
}

export interface SubgraphEdge {
  id: string;
  source: string;
  target: string;
  edge_type: string;
  line_style: "solid" | "dashed";
}

export interface SubgraphResponse {
  commit_sha: string | null;
  nodes: SubgraphNode[];
  edges: SubgraphEdge[];
  truncated: boolean;
  total_entities: number;
}

export interface AnalyticsResponse {
  retrieval_summary: {
    total_requests: number;
    cache_hit_rate: number;
    total_estimated_tokens: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
  };
  context_health: {
    total_records: number;
    by_freshness_status: Record<string, number>;
    open_conflicts: number;
    unacknowledged_impacts: number;
  };
}

export interface ConflictItem {
  id: string;
  record_a_id: string;
  record_b_id: string;
  reason: string;
  status: string;
}

export interface CheckpointHistoryItem {
  id: string;
  task_id: string;
  task_title: string;
  checkpoint_status: string;
  supersedes_id: string | null;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message);
  }
}

export interface AgentsWithKeysResult {
  agents: AgentItem[];
  keysByAgent: Record<string, AgentKeyItem[]>;
  latestUsedAt: string | null;
  keysForbidden: boolean;
}

export async function loadAgentsWithKeys(): Promise<AgentsWithKeysResult> {
  const agentPage = await apiFetch<{ items: AgentItem[] }>("/api/v1/agents");
  let keysForbidden = false;
  const entries = await Promise.all(
    agentPage.items.map(async (ag) => {
      try {
        const ks = await apiFetch<AgentKeyItem[]>(`/api/v1/agents/${ag.id}/keys`);
        return [ag.id, ks] as const;
      } catch (err) {
        if (err instanceof ApiError && err.status === 403) keysForbidden = true;
        return [ag.id, [] as AgentKeyItem[]] as const;
      }
    })
  );
  const keysByAgent = Object.fromEntries(entries);
  const latestUsedAt =
    Object.values(keysByAgent)
      .flat()
      .filter((k) => !k.revoked_at && k.last_used_at)
      .map((k) => k.last_used_at as string)
      .sort()
      .reverse()[0] ?? null;
  return { agents: agentPage.items, keysByAgent, latestUsedAt, keysForbidden };
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.error?.message) msg = body.error.message;
    } catch {
      // keep default message
    }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204 || res.headers.get("content-length") === "0") {
    return undefined as T;
  }
  return (await res.json()) as T;
}
