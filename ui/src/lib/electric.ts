// Electric shape helpers — typed wrappers around @electric-sql/react useShape().

export const ELECTRIC_URL =
  (import.meta as any).env?.VITE_ELECTRIC_URL ?? "http://localhost:3100";

export interface Session {
  id: string;
  title: string | null;
  created_at: string;
  last_active_at: string;
}

export interface AgentRun {
  id: string;
  session_id: string | null;
  agent_name: string;
  prompt: string;
  status: "running" | "completed" | "failed" | "cancelled";
  result: string | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface AgentEvent {
  id: number;
  run_id: string;
  seq: number;
  ts: string;
  kind: "thought" | "tool_call" | "tool_result" | "message" | "error" | "status";
  name: string | null;
  payload: Record<string, unknown>;
}

export const sessionsShape = {
  url: `${ELECTRIC_URL}/v1/shape`,
  params: { table: "sessions" },
};

export const runsShape = {
  url: `${ELECTRIC_URL}/v1/shape`,
  params: { table: "agent_runs" },
};

// Note: we deliberately do NOT use a per-run `where` clause here.
// Electric 1.0.46 has trouble materialising filtered shapes when rows
// are streaming in mid-flight (rows can be dropped from the snapshot).
// The events table stays small during a hackathon, so we subscribe to
// the whole table and filter client-side.
export const eventsShape = {
  url: `${ELECTRIC_URL}/v1/shape`,
  params: { table: "agent_events" },
};
