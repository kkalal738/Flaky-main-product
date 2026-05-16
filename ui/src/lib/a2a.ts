// Fire-and-forget A2A send. We pass `contextId` so the server can group
// this turn with other turns in the same session (multi-turn chat).

export async function sendA2AMessage(
  prompt: string,
  sessionId: string,
): Promise<void> {
  const body = {
    jsonrpc: "2.0",
    id: crypto.randomUUID(),
    method: "message/send",
    params: {
      message: {
        role: "user",
        parts: [{ kind: "text", text: prompt }],
        messageId: crypto.randomUUID(),
        contextId: sessionId,
      },
    },
  };

  fetch("/a2a/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).catch((e) => console.error("a2a send failed", e));
}
