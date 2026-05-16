import { useShape } from "@electric-sql/react";
import { useEffect, useMemo, useState } from "react";
import { ChatView } from "./components/ChatView";
import { SessionList } from "./components/SessionList";
import { Trace } from "./components/Trace";
import { AgentRun, Session, runsShape, sessionsShape } from "./lib/electric";

export default function App() {
  const { data: sessions = [] } = useShape<Session>(sessionsShape);
  const { data: runs = [] } = useShape<AgentRun>(runsShape);

  // The currently active session. A "draft" session is one the user just
  // created via + New; it exists only in browser state until the first
  // prompt creates the row server-side.
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [draftSessionId, setDraftSessionId] = useState<string | null>(null);

  // Pin a specific run for the Trace pane, or follow the latest in this session.
  const [manualRunId, setManualRunId] = useState<string | null>(null);
  const [followLatestRun, setFollowLatestRun] = useState(true);

  // On first load, pick the most recently active session (if any).
  useEffect(() => {
    if (activeSessionId || draftSessionId) return;
    if (sessions.length === 0) return;
    const newest = [...sessions].sort(
      (a, b) => new Date(b.last_active_at).getTime() - new Date(a.last_active_at).getTime(),
    )[0];
    setActiveSessionId(newest.id);
  }, [sessions, activeSessionId, draftSessionId]);

  // Once the draft session shows up server-side, promote it to active.
  useEffect(() => {
    if (!draftSessionId) return;
    if (sessions.some((s) => s.id === draftSessionId)) {
      setActiveSessionId(draftSessionId);
      setDraftSessionId(null);
    }
  }, [sessions, draftSessionId]);

  const currentSessionId = draftSessionId ?? activeSessionId;

  const sessionRuns = useMemo(
    () =>
      runs
        .filter((r) => r.session_id === currentSessionId)
        .sort(
          (a, b) =>
            new Date(a.started_at).getTime() - new Date(b.started_at).getTime(),
        ),
    [runs, currentSessionId],
  );

  const latestRunInSession = sessionRuns[sessionRuns.length - 1]?.id ?? null;
  const selectedRunId = followLatestRun ? latestRunInSession : manualRunId;
  const selectedRun = runs.find((r) => r.id === selectedRunId) ?? null;

  const handleNewSession = () => {
    const id = crypto.randomUUID();
    setDraftSessionId(id);
    setActiveSessionId(null);
    setManualRunId(null);
    setFollowLatestRun(true);
  };

  const handlePickSession = (id: string) => {
    setActiveSessionId(id);
    setDraftSessionId(null);
    setManualRunId(null);
    setFollowLatestRun(true);
  };

  const handleSent = () => {
    setFollowLatestRun(true);
    setManualRunId(null);
  };

  const handlePickRun = (id: string) => {
    setManualRunId(id);
    setFollowLatestRun(false);
  };

  // Bootstrap: if no session is active at all, create a draft so the chat is usable.
  useEffect(() => {
    if (!currentSessionId && sessions.length === 0) {
      handleNewSession();
    }
  }, [currentSessionId, sessions.length]);

  return (
    <div className="app">
      <aside className="col left">
        <SessionList
          sessions={sessions}
          selectedId={currentSessionId}
          onSelect={handlePickSession}
          onNew={handleNewSession}
        />
      </aside>

      <main className="col middle">
        {currentSessionId ? (
          <ChatView
            sessionId={currentSessionId}
            runs={runs}
            selectedRunId={selectedRunId}
            onSelectRun={handlePickRun}
            onSent={handleSent}
            isNew={draftSessionId === currentSessionId}
          />
        ) : (
          <div className="empty">No session selected.</div>
        )}
      </main>

      <aside className="col right">
        <Trace run={selectedRun} />
      </aside>
    </div>
  );
}
