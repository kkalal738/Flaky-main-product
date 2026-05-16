"""BaseA2AExecutor: wires any LangGraph compiled graph into the A2A protocol,
streams every step into Postgres (for Electric → UI), and traces to Langfuse.

Subclass it: implement `build_graph()` and `agent_name`, done.
"""
from __future__ import annotations

import logging
import traceback
from abc import ABC, abstractmethod
from typing import Any

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import Part, TaskState, TextPart
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph.state import CompiledStateGraph

from .events import EventEmitter
from .langfuse_client import get_langfuse_handler

logger = logging.getLogger(__name__)


class BaseA2AExecutor(AgentExecutor, ABC):
    """Reusable A2A executor. Subclasses only build the graph."""

    agent_name: str = "unnamed-agent"

    def __init__(self):
        self._graph: CompiledStateGraph | None = None

    @abstractmethod
    async def build_graph(self) -> CompiledStateGraph:
        """Return a compiled LangGraph. Called once per process. Async so
        subclasses can do network init (e.g. loading MCP tools)."""

    async def graph(self) -> CompiledStateGraph:
        if self._graph is None:
            self._graph = await self.build_graph()
        return self._graph

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        if not context.current_task:
            await updater.submit()
        await updater.start_work()

        prompt = self._extract_prompt(context.message.parts)
        run_id = context.task_id
        # context_id is A2A's session-equivalent; we promote it to session_id.
        # If absent (e.g. legacy client), fall back to a fresh per-run session.
        session_id = context.context_id or run_id

        emitter = EventEmitter(
            run_id=run_id, session_id=session_id, agent_name=self.agent_name
        )
        await emitter.start_run(prompt=prompt)
        await emitter.emit(
            "status",
            name="started",
            payload={"prompt": prompt, "session_id": session_id},
        )

        final_text = ""
        try:
            await updater.update_status(
                TaskState.working,
                message=updater.new_agent_message(
                    [Part(root=TextPart(text=f"{self.agent_name} thinking..."))]
                ),
            )

            graph = await self.graph()
            callbacks = []
            handler = get_langfuse_handler()
            if handler is not None:
                callbacks.append(handler)

            # thread_id == session_id so MemorySaver carries prior turns across
            # multiple runs in the same session (i.e. real multi-turn chat).
            config: dict[str, Any] = {
                "configurable": {"thread_id": session_id},
                "callbacks": callbacks,
                "metadata": {
                    "agent": self.agent_name,
                    "run_id": run_id,
                    "session_id": session_id,
                },
                "run_name": f"{self.agent_name}:{run_id[:8]}",
                "recursion_limit": 16,
            }

            inputs = {"messages": [HumanMessage(content=prompt)]}

            async for event in graph.astream_events(inputs, config=config, version="v2"):
                final_text = await self._handle_event(event, emitter, updater, final_text)

            # Fallback: if streaming events didn't surface a final text (some
            # langgraph versions skip on_chat_model_end content), pull it from
            # the graph's final state.
            if not final_text:
                try:
                    state = await graph.aget_state(config)
                    msgs = (state.values or {}).get("messages", [])
                    for m in reversed(msgs):
                        content = getattr(m, "content", None)
                        if isinstance(content, str) and content.strip():
                            final_text = content
                            await emitter.emit(
                                "thought",
                                name="final",
                                payload={"text": final_text},
                            )
                            break
                except Exception:
                    logger.exception("could not fetch final state")

            await updater.add_artifact(
                [Part(root=TextPart(text=final_text or "(no output)"))]
            )
            await updater.complete()
            await emitter.emit("status", name="completed", payload={"final": final_text})
            await emitter.finish_run("completed", result=final_text)

        except Exception as e:
            tb = traceback.format_exc()
            logger.exception("agent failed")
            await emitter.emit("error", name=type(e).__name__, payload={"message": str(e), "traceback": tb})
            await emitter.finish_run("failed", error=str(e))
            await updater.update_status(
                TaskState.failed,
                message=updater.new_agent_message(
                    [Part(root=TextPart(text=f"{type(e).__name__}: {e}"))]
                ),
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.update_status(
            TaskState.cancelled,
            message=updater.new_agent_message([Part(root=TextPart(text="cancelled"))]),
        )
        emitter = EventEmitter(
            run_id=context.task_id,
            session_id=context.context_id or context.task_id,
            agent_name=self.agent_name,
        )
        await emitter.finish_run("cancelled")

    # ---- helpers --------------------------------------------------

    def _extract_prompt(self, parts: list[Part]) -> str:
        chunks = [p.root.text for p in parts if isinstance(p.root, TextPart)]
        return " ".join(chunks).strip()

    async def _handle_event(
        self,
        event: dict[str, Any],
        emitter: EventEmitter,
        updater: TaskUpdater,
        final_text: str,
    ) -> str:
        """Translate a LangGraph stream event into a UI-visible event row.

        We intentionally only forward the high-signal events (model thoughts,
        tool calls, tool results, final message) so the UI timeline stays clean.
        """
        ev_type = event.get("event")
        name = event.get("name")
        data = event.get("data") or {}

        if ev_type == "on_chat_model_end":
            output = data.get("output")
            ai_msg = output if isinstance(output, AIMessage) else None
            if ai_msg is None:
                gens = getattr(output, "generations", None)
                if gens and gens[0]:
                    ai_msg = getattr(gens[0][0], "message", None)
            if ai_msg is None:
                return final_text

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if tool_calls:
                # tool_calls here are duplicated by on_tool_start events for the
                # ReAct prebuilt; we let on_tool_start be the source of truth
                # to avoid double rows. Nothing to emit.
                return final_text

            content = ai_msg.content
            if not content:
                return final_text
            txt = content if isinstance(content, str) else str(content)
            await emitter.emit("thought", name=name, payload={"text": txt})
            final_text = txt
            await updater.update_status(
                TaskState.working,
                message=updater.new_agent_message(
                    [Part(root=TextPart(text=txt[:400]))]
                ),
            )
            return final_text

        if ev_type == "on_tool_end":
            out = data.get("output")
            if isinstance(out, ToolMessage):
                content = out.content
            else:
                content = out
            text = content if isinstance(content, str) else str(content)
            await emitter.emit(
                "tool_result",
                name=name,
                payload={"output": text[:8000]},  # truncate huge payloads
            )
            return final_text

        if ev_type == "on_tool_start":
            await emitter.emit(
                "tool_call",
                name=name,
                payload={"args": data.get("input", {})},
            )
            return final_text

        return final_text
