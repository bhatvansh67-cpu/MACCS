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
  source_type: string;
  source_reference: string;
  valid_from_commit: string | null;
  created_at: string;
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

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message);
  }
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
  return (await res.json()) as T;
}
