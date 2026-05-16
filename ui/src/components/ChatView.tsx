import { useEffect, useMemo, useRef } from "react";
import { AgentRun } from "../lib/electric";
import { Composer } from "./Composer";

export function ChatView({
  sessionId,
  runs,
  selectedRunId,
  onSelectRun,
  onSent,
  isNew,
}: {
  sessionId: string;
  runs: AgentRun[];
  selectedRunId: string | null;
  onSelectRun: (id: string) => void;
  onSent: () => void;
  isNew: boolean;
}) {
  const sessionRuns = useMemo(
    () =>
      runs
        .filter((r) => r.session_id === sessionId)
        .sort(
          (a, b) =>
            new Date(a.started_at).getTime() - new Date(b.started_at).getTime(),
        ),
    [runs, sessionId],
  );

  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [sessionRuns.length, sessionRuns[sessionRuns.length - 1]?.status]);

  return (
    <div className="chat">
      <div className="chat-scroll">
        {isNew && sessionRuns.length === 0 && (
          <div className="empty">
            New session — send a message to start.
          </div>
        )}
        {sessionRuns.map((r) => (
          <RunBubbles
            key={r.id}
            run={r}
            selected={selectedRunId === r.id}
            onSelect={() => onSelectRun(r.id)}
          />
        ))}
        <div ref={endRef} />
      </div>
      <Composer sessionId={sessionId} onSent={onSent} />
    </div>
  );
}

function RunBubbles({
  run,
  selected,
  onSelect,
}: {
  run: AgentRun;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <div className={`turn ${selected ? "selected" : ""}`} onClick={onSelect}>
      <div className="bubble user">
        <div className="bubble-label">You</div>
        <div className="bubble-body">{run.prompt}</div>
      </div>

      <div className={`bubble agent ${run.status}`}>
        <div className="bubble-label">
          Agent · <span className={`status-pill ${run.status}`}>{run.status}</span>
        </div>
        <div className="bubble-body">
          {run.status === "running" && !run.result && <PulsingDots />}
          {run.result && <span>{run.result}</span>}
          {run.status === "failed" && !run.result && (
            <span style={{ color: "var(--error)" }}>
              {run.error || "Failed"}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

function PulsingDots() {
  return (
    <span className="inline-dots">
      <span /> <span /> <span />
    </span>
  );
}
