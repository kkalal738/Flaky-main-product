import { Session } from "../lib/electric";

export function SessionList({
  sessions,
  selectedId,
  onSelect,
  onNew,
}: {
  sessions: Session[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
}) {
  const sorted = [...sessions].sort(
    (a, b) => new Date(b.last_active_at).getTime() - new Date(a.last_active_at).getTime(),
  );

  return (
    <div className="sessions">
      <div className="sessions-head">
        <h2>Sessions</h2>
        <button className="new-btn" onClick={onNew}>+ New</button>
      </div>
      {sorted.length === 0 && (
        <div style={{ color: "var(--muted)", padding: "8px 4px" }}>
          No sessions yet. Hit <b>+ New</b> →
        </div>
      )}
      {sorted.map((s) => (
        <div
          key={s.id}
          className={`session-card ${selectedId === s.id ? "active" : ""}`}
          onClick={() => onSelect(s.id)}
        >
          <div className="title">{s.title || "Untitled session"}</div>
          <div className="meta">{new Date(s.last_active_at).toLocaleString()}</div>
        </div>
      ))}
    </div>
  );
}
