import { useShape } from "@electric-sql/react";
import { useMemo } from "react";
import { AgentEvent, AgentRun, eventsShape } from "../lib/electric";

function formatPayload(p: Record<string, unknown>): string {
  if (typeof p.text === "string") return p.text;
  if (typeof p.output === "string") return p.output;
  return JSON.stringify(p, null, 2);
}

export function Trace({ run }: { run: AgentRun | null }) {
  return (
    <div className="trace">
      <h2>Thought process</h2>
      {!run ? (
        <div style={{ color: "var(--muted)" }}>
          Select a run on the left to inspect its reasoning.
        </div>
      ) : (
        <TraceForRun run={run} />
      )}
    </div>
  );
}

function TraceForRun({ run }: { run: AgentRun }) {
  // Subscribe to ALL events, then filter by run id client-side.
  const { data = [] } = useShape<AgentEvent>(eventsShape);

  const ordered = useMemo(
    () =>
      data
        .filter((e) => e.run_id === run.id)
        .sort((a, b) => a.seq - b.seq),
    [data, run.id],
  );

  const isRunning = run.status === "running";
  const last = ordered[ordered.length - 1];

  return (
    <>
      <div className="trace-meta">
        <span className={`status-pill ${run.status}`}>{run.status}</span>
        <span className="trace-prompt">
          "{run.prompt.slice(0, 80)}{run.prompt.length > 80 ? "…" : ""}"
        </span>
        <span className="trace-count">{ordered.length} events</span>
      </div>

      {ordered.length === 0 && !isRunning && (
        <div style={{ color: "var(--muted)" }}>No events.</div>
      )}

      {ordered.map((e) => (
        <div key={e.id} className={`event ${e.kind}`}>
          <div className="hd">
            <span>
              #{e.seq} · {e.kind}
              {e.name ? ` · ${e.name}` : ""}
            </span>
            <span>{new Date(e.ts).toLocaleTimeString()}</span>
          </div>
          <pre className="body">{formatPayload(e.payload)}</pre>
        </div>
      ))}

      {isRunning && <ThinkingIndicator last={last} />}
    </>
  );
}

function ThinkingIndicator({ last }: { last: AgentEvent | undefined }) {
  return (
    <div className="thinking">
      <span className="thinking-dot" />
      <span className="thinking-dot" />
      <span className="thinking-dot" />
      <span className="thinking-label">{describe(last)}</span>
    </div>
  );
}

function describe(e: AgentEvent | undefined): string {
  if (!e) return "Agent is starting up…";
  if (e.kind === "tool_call") return `Running tool: ${e.name ?? "?"}…`;
  if (e.kind === "tool_result") return "Deciding next step…";
  if (e.kind === "thought") return "Thinking…";
  if (e.kind === "status" && e.name === "started") return "Agent is starting up…";
  return "Working…";
}
