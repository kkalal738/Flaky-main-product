import { useState } from "react";
import { sendA2AMessage } from "../lib/a2a";

export function Composer({
  sessionId,
  onSent,
  placeholder = "Type a message…",
}: {
  sessionId: string;
  onSent: () => void;
  placeholder?: string;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!text.trim() || busy) return;
    setBusy(true);
    try {
      await sendA2AMessage(text.trim(), sessionId);
      onSent();
      setText("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="composer">
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit();
        }}
      />
      <button disabled={busy || !text.trim()} onClick={submit}>
        {busy ? "Sending…" : "Send (⌘/Ctrl+Enter)"}
      </button>
    </div>
  );
}
