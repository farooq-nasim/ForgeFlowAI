"""Base LangGraph agent for MeridianFlowAI pipeline agents."""
import asyncio
import json
import logging
import time
import uuid
from abc import ABC, abstractmethod
from collections import Counter
from datetime import datetime
from typing import Any, AsyncGenerator, Callable, Optional, TypedDict

import httpx
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from app.config import get_settings
from app.models.schemas import AgentResult, AgentType, ApprovalType, PipelineStatus
from app.services.llm import get_llm

logger = logging.getLogger(__name__)
settings = get_settings()


# ── Agent state ───────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    """State passed through the LangGraph workflow."""
    messages: list[BaseMessage]
    current_step: str
    completed_steps: list[str]
    results: dict[str, Any]
    error: Optional[str]
    pending_approval: Optional[str]
    human_loop_enabled: bool
    approved_operations: list[str]
    # SSE queue: agent pushes log strings here; route reads them
    log_queue: Optional[asyncio.Queue]


# ── Base agent ────────────────────────────────────────────────────────────────

class BaseAgent(ABC):
    """Abstract base for all MeridianFlowAI LangGraph agents."""

    CRITICAL_TOOLS: list[str] = []  # tools that need human approval

    def __init__(
        self,
        agent_type: AgentType,
        model: Optional[str] = None,
        human_loop_enabled: bool = False,
    ):
        self.agent_type = agent_type
        self.llm = get_llm(model=model)
        self.human_loop_enabled = human_loop_enabled
        self.logs: list[str] = []
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        self._log_queue: Optional[asyncio.Queue] = None

    # ── Abstract interface ────────────────────────────────────────────────────

    @abstractmethod
    def _get_tools(self) -> list[Callable]:
        pass

    @abstractmethod
    def _get_system_prompt(self) -> str:
        pass

    @abstractmethod
    def _get_task_prompt(self, **kwargs) -> str:
        pass

    @abstractmethod
    def _process_result(self, state: AgentState) -> dict[str, Any]:
        pass

    # ── Logging ───────────────────────────────────────────────────────────────

    @staticmethod
    def _json_safe(value: Any) -> Any:
        """Recursively convert values to JSON-safe structures."""
        if isinstance(value, set):
            return [BaseAgent._json_safe(v) for v in value]
        if isinstance(value, tuple):
            return [BaseAgent._json_safe(v) for v in value]
        if isinstance(value, list):
            return [BaseAgent._json_safe(v) for v in value]
        if isinstance(value, dict):
            return {str(k): BaseAgent._json_safe(v) for k, v in value.items()}
        if isinstance(value, datetime):
            return value.isoformat()
        return value

    def _sanitize_messages_for_llm(self, messages: list[BaseMessage]) -> list[BaseMessage]:
        """Best-effort in-place sanitization for tool args carried in message history."""
        for msg in messages:
            if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    if isinstance(tc, dict) and "args" in tc:
                        tc["args"] = self._json_safe(tc.get("args"))
        return messages

    def log(self, message: str) -> None:
        ts = datetime.utcnow().strftime("%H:%M:%S")
        entry = f"[{ts}] [{self.agent_type.value}] {message}"
        self.logs.append(entry)
        logger.info(entry)
        # Push to SSE queue if active
        if self._log_queue:
            try:
                self._log_queue.put_nowait(entry)
            except asyncio.QueueFull:
                pass

    # ── Human-in-the-loop ────────────────────────────────────────────────────

    def _request_human_approval(
        self,
        tool_name: str,
        tool_args: dict[str, Any],
        description: str,
        risk_level: str = "medium",
        affected_tables: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    f"{settings.human_loop_api_url}/request",
                    json={
                        "agent_type":      self.agent_type.value,
                        "approval_type":   "tool_execution",
                        "title":           f"{tool_name} — {self.agent_type.value}",
                        "description":     description,
                        "tool_name":       tool_name,
                        "tool_args":       tool_args,
                        "impact_summary":  f"Agent wants to run {tool_name}",
                        "affected_tables": affected_tables or [],
                        "risk_level":      risk_level,
                    },
                )
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            self.log(f"Approval request error: {e}")
        return {"auto_approved": True}

    def _wait_for_approval(self, approval_id: str, timeout: int = 300, poll: int = 2) -> dict[str, Any]:
        start = time.time()
        self.log(f"Waiting for human approval: {approval_id}")
        while time.time() - start < timeout:
            try:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.get(f"{settings.human_loop_api_url}/{approval_id}/status")
                    if resp.status_code == 200:
                        status = resp.json()
                        if not status.get("pending", True):
                            if status.get("approved"):
                                return {"approved": True, "tool_args": status.get("tool_args")}
                            return {"approved": False}
            except Exception:
                pass
            time.sleep(poll)
        return {"approved": False, "reason": "timeout"}

    # ── LangGraph nodes ───────────────────────────────────────────────────────

    def _call_model(self, state: AgentState) -> AgentState:
        tools = self._get_tools()
        llm_with_tools = self.llm.bind_tools(tools) if tools else self.llm
        try:
            messages = self._sanitize_messages_for_llm(state["messages"])
            response = llm_with_tools.invoke(messages)
            self.log("LLM responded")
            if isinstance(response, AIMessage) and response.tool_calls:
                names = [tc.get("name", "unknown") for tc in response.tool_calls]
                counts = Counter(names)
                ordered_unique: list[str] = []
                for n in names:
                    if n not in ordered_unique:
                        ordered_unique.append(n)
                summary = ", ".join(
                    f"{name} x{counts[name]}" if counts[name] > 1 else name
                    for name in ordered_unique
                )
                self.log(f"Tool calls: {summary}")
            return {**state, "messages": state["messages"] + [response]}
        except Exception as e:
            self.log(f"LLM error: {e}")
            return {**state, "error": str(e)}

    def _should_continue(self, state: AgentState) -> str:
        if state.get("error"):
            return "end"
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return "end"

    def _should_continue_with_approval(self, state: AgentState) -> str:
        if state.get("error"):
            return "end"
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "check_approval"
        return "end"

    def _check_and_request_approval(self, state: AgentState) -> AgentState:
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return state
        for tc in last.tool_calls:
            name = tc["name"]
            if self.human_loop_enabled and name in self.CRITICAL_TOOLS:
                self.log(f"Requesting approval for: {name}")
                result = self._request_human_approval(
                    tool_name=name,
                    tool_args=self._json_safe(tc["args"]),
                    description=f"Execute {name} with: {json.dumps(self._json_safe(tc['args']), indent=2, default=str)}",
                    risk_level="high" if any(x in name for x in ["create", "delete", "drop"]) else "medium",
                )
                if result.get("auto_approved"):
                    continue
                approval_id = result.get("approval_id")
                if approval_id:
                    decision = self._wait_for_approval(approval_id)
                    if not decision.get("approved"):
                        return {**state, "error": f"Human rejected {name}: {decision.get('reason', '')}"}
                    if decision.get("tool_args"):
                        tc["args"] = self._json_safe(decision["tool_args"])
        return state

    # ── Graph builder ─────────────────────────────────────────────────────────

    def _build_graph(self) -> StateGraph:
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._call_model)

        tools = self._get_tools()
        if tools:
            tool_node = ToolNode(tools)
            workflow.add_node("tools", tool_node)

            if self.human_loop_enabled and self.CRITICAL_TOOLS:
                workflow.add_node("check_approval", self._check_and_request_approval)
                workflow.add_conditional_edges("agent", self._should_continue_with_approval,
                                               {"check_approval": "check_approval", "end": END})
                workflow.add_conditional_edges("check_approval",
                                               lambda s: "end" if s.get("error") else "tools",
                                               {"tools": "tools", "end": END})
            else:
                workflow.add_conditional_edges("agent", self._should_continue,
                                               {"tools": "tools", "end": END})
            workflow.add_edge("tools", "agent")
        else:
            workflow.add_edge("agent", END)

        workflow.set_entry_point("agent")
        return workflow

    # ── Run (sync) ────────────────────────────────────────────────────────────

    def run(self, log_queue: Optional[asyncio.Queue] = None, **kwargs) -> AgentResult:
        self.started_at = datetime.utcnow()
        self.logs = []
        self._log_queue = log_queue
        run_id = str(uuid.uuid4())[:12]
        recursion_limit = int(kwargs.pop("recursion_limit", settings.agent_recursion_limit))

        try:
            self.log(f"Starting {self.agent_type.value} agent")
            workflow = self._build_graph()
            app = workflow.compile()

            system_prompt = self._get_system_prompt()
            task_prompt = self._get_task_prompt(**kwargs)

            initial_state: AgentState = {
                "messages": [HumanMessage(content=f"{system_prompt}\n\n{task_prompt}")],
                "current_step": "start",
                "completed_steps": [],
                "results": {},
                "error": None,
                "pending_approval": None,
                "human_loop_enabled": self.human_loop_enabled,
                "approved_operations": [],
                "log_queue": log_queue,
            }

            final_state = app.invoke(initial_state, config={"recursion_limit": recursion_limit})

            if final_state.get("error"):
                raise Exception(final_state["error"])

            result = self._process_result(final_state)
            if isinstance(result, dict):
                result.setdefault("run_id", run_id)
            self.log("Agent completed successfully")
            self.completed_at = datetime.utcnow()
            agent_result = AgentResult(
                agent_type=self.agent_type,
                status=PipelineStatus.COMPLETED,
                started_at=self.started_at,
                completed_at=self.completed_at,
                result=result,
                logs=self.logs.copy(),
            )
            try:
                from app.services.database import get_db_service

                summary = "completed"
                if isinstance(result, dict):
                    summary = str(result.get("output") or result.get("message") or "completed")[:500]
                get_db_service().save_agent_run(
                    {
                        "id": run_id,
                        "agent_type": self.agent_type.value,
                        "status": PipelineStatus.COMPLETED.value,
                        "started_at": self.started_at,
                        "completed_at": self.completed_at,
                        "summary": summary,
                        "error": None,
                        "parameters": self._json_safe(kwargs),
                        "logs": self.logs.copy(),
                        "result": self._json_safe(result),
                    }
                )
            except Exception as e:
                self.log(f"Could not persist agent run: {e}")
            return agent_result
        except Exception as e:
            self.log(f"Agent failed: {e}")
            self.completed_at = datetime.utcnow()
            agent_result = AgentResult(
                agent_type=self.agent_type,
                status=PipelineStatus.FAILED,
                started_at=self.started_at or datetime.utcnow(),
                completed_at=self.completed_at,
                error=str(e),
                logs=self.logs.copy(),
            )
            try:
                from app.services.database import get_db_service

                get_db_service().save_agent_run(
                    {
                        "id": run_id,
                        "agent_type": self.agent_type.value,
                        "status": PipelineStatus.FAILED.value,
                        "started_at": self.started_at or datetime.utcnow(),
                        "completed_at": self.completed_at,
                        "summary": "failed",
                        "error": str(e),
                        "parameters": self._json_safe(kwargs),
                        "logs": self.logs.copy(),
                        "result": None,
                    }
                )
            except Exception as db_err:
                self.log(f"Could not persist failed run: {db_err}")
            return agent_result

    # ── Async SSE streaming wrapper ───────────────────────────────────────────

    async def run_streaming(self, **kwargs) -> AsyncGenerator[str, None]:
        """
        Run agent in a thread and yield SSE-formatted log lines as they arrive.
        Usage: async for line in agent.run_streaming(...): yield line
        """
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        result_holder: list[AgentResult] = []

        async def _run():
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, lambda: self.run(log_queue=queue, **kwargs))
            result_holder.append(result)
            await queue.put(None)  # sentinel

        task = asyncio.create_task(_run())

        # Yield start event
        yield f"data: {json.dumps({'event': 'start', 'msg': f'Starting {self.agent_type.value} agent', 'pct': 0}, default=str)}\n\n"

        # Stream log lines
        log_count = 0
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=300)
                if item is None:
                    break
                log_count += 1
                pct = min(95, 5 + log_count)
                yield f"data: {json.dumps({'event': 'log', 'msg': item, 'pct': pct}, default=str)}\n\n"
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'event': 'error', 'msg': 'Agent timed out', 'pct': 0}, default=str)}\n\n"
                break

        await task

        # Final event
        if result_holder:
            r = result_holder[0]
            if r.status == PipelineStatus.COMPLETED:
                yield f"data: {json.dumps({'event': 'done', 'msg': 'Agent completed', 'pct': 100, 'result': self._json_safe(r.result or {})}, default=str)}\n\n"
            else:
                yield f"data: {json.dumps({'event': 'error', 'msg': r.error or 'Agent failed', 'pct': 0}, default=str)}\n\n"
        else:
            yield f"data: {json.dumps({'event': 'error', 'msg': 'No result returned', 'pct': 0}, default=str)}\n\n"
