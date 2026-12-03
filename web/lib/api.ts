/** Typed client for the FastAPI service. All displayed values come from it. */

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);

export interface EvalRun {
  id: string;
  git_sha: string;
  case_version: string;
  metrics: Record<string, number>;
  per_case: Array<Record<string, unknown>>;
  judge_mode?: string;
  adapter_mode?: string;
  synthetic?: boolean;
  measured?: boolean;
  seed?: boolean;
  baseline_measured?: boolean;
  baseline_seed?: boolean;
}

export interface RunDiff {
  baseline_id: string;
  candidate_id: string;
  deltas: Record<string, number>;
  reasons: string[];
}

export interface GateDecision {
  passed: boolean;
  reasons: string[];
}

export interface DiffResponse {
  diff: RunDiff;
  decision: GateDecision;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`GET ${path} failed with HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export function listRuns(): Promise<EvalRun[]> {
  return getJson<EvalRun[]>("/runs");
}

export function getRun(id: string): Promise<EvalRun> {
  return getJson<EvalRun>(`/runs/${encodeURIComponent(id)}`);
}

export function getDiff(id: string, baseline: string): Promise<DiffResponse> {
  return getJson<DiffResponse>(
    `/runs/${encodeURIComponent(id)}/diff?baseline=${encodeURIComponent(baseline)}`,
  );
}
