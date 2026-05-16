import { AgentRun } from "../lib/electric";

export function RunList({
  selectedId,
  onSelect,
  runs,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
  runs: AgentRun[];
}) {
  const sorted = [...runs].sort(
    (a, b) => new Date(b.started_at).getTime() - new Date(a.started_at).getTime(),
  );

  return (
    <div>
      <h2>Runs</h2>
      {sorted.length === 0 && (
        <div style={{ color: "var(--muted)" }}>No runs yet. Send a prompt →</div>
      )}
      {sorted.map((r) => (
        <div
          key={r.id}
          className={`run-card ${selectedId === r.id ? "active" : ""}`}
          onClick={() => onSelect(r.id)}
        >
          <div>{r.prompt.slice(0, 60)}{r.prompt.length > 60 ? "…" : ""}</div>
          <div className="meta">
            <span className={`status ${r.status}`}>{r.status}</span>
            {"  ·  "}
            {new Date(r.started_at).toLocaleTimeString()}
          </div>
        </div>
      ))}
    </div>
  );
}
