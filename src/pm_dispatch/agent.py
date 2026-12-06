"""Dispatch agent on Google ADK, with a deterministic offline mode.

The four tools are plain typed functions bound to a :class:`DispatchEnv`. Workflow rules live
in one place, :func:`plan_next`:

* With ``GOOGLE_API_KEY`` set (or Vertex AI configured) the ADK ``LlmAgent`` is driven by a
  Gemini model and follows the same rules through its instruction.
* Without a key, the *same* ADK agent, tools and runner run with :class:`PlannerLlm`, a model
  stand-in that emits tool calls from ``plan_next``. No network, same tool-call trace.
"""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncGenerator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from pm_dispatch.env import DispatchEnv

APP_NAME = "pm_dispatch"
DEFAULT_MODEL = os.environ.get("PM_DISPATCH_MODEL", "gemini-3.5-flash")

INSTRUCTION = """You are a maintenance dispatcher for a fleet of IoT-connected equipment.
You receive a line 'Devices: ID1, ID2, ...' and review each device in order.
For every device:
1. Call get_device_health. If its status is not 'ok', or it already has an open_work_order,
   move on to the next device.
2. Call estimate_rul.
3. Only if dispatch_recommended is true: call create_work_order using the priority returned by
   estimate_rul, the required_skill returned by get_device_health, est_rul_days from
   estimate_rul, and a one-sentence reason. Then call assign_technician with the new
   work_order_id.
Never invent device ids, priorities or skills, and never create an order when
dispatch_recommended is false. Finish with a short summary of the orders you created."""


# --------------------------------------------------------------------------- tools


def build_tools(env: DispatchEnv) -> list[Callable[..., dict]]:
    """Bind the four ADK tools to an environment. ADK reads names, hints and docstrings."""

    def get_device_health(device_id: str) -> dict:
        """Get the current health of one device from its telemetry.

        Args:
            device_id: Fleet device id, for example 'D0042'.

        Returns:
            A dict with status ('ok', 'failed', 'insufficient_data' or 'error'). When status is
            'ok' it also has condition, suspected_fault, required_skill, signal z-scores, the
            latest readings, region and open_work_order (a work order id or None).
        """
        return env.get_device_health(device_id)

    def estimate_rul(device_id: str) -> dict:
        """Estimate remaining useful life (days) and failure risk for one device.

        Args:
            device_id: Fleet device id.

        Returns:
            A dict with rul_days_estimate, risk_within_horizon, dispatch_recommended and,
            when dispatch is recommended, the priority (P1, P2 or P3) to use.
        """
        return env.estimate_rul(device_id)

    def create_work_order(
        device_id: str, priority: str, skill: str, reason: str, est_rul_days: float
    ) -> dict:
        """Create a maintenance work order for a device.

        Args:
            device_id: Fleet device id.
            priority: 'P1', 'P2' or 'P3', as returned by estimate_rul.
            skill: Required skill: 'electrical', 'mechanical' or 'network'.
            reason: One sentence explaining why the order is needed.
            est_rul_days: Estimated remaining useful life in days.

        Returns:
            A dict with status 'created' and the work order, or 'duplicate' / 'error'.
        """
        return env.create_work_order(device_id, priority, skill, reason, est_rul_days)

    def assign_technician(work_order_id: str) -> dict:
        """Assign the best qualified technician to a work order and schedule the visit.

        Args:
            work_order_id: Id returned by create_work_order, for example 'WO-00001'.

        Returns:
            A dict with technician_id, technician_region, out_of_region and scheduled_day.
        """
        return env.assign_technician(work_order_id)

    return [get_device_health, estimate_rul, create_work_order, assign_technician]


# --------------------------------------------------------------------------- planner


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ToolRecord:
    name: str
    args: dict[str, Any]
    result: dict[str, Any]


def plan_next(device_ids: Sequence[str], history: Sequence[ToolRecord]) -> ToolCall | None:
    """Deterministic workflow: the next tool call given what has happened, or None when done."""
    for dev in device_ids:
        mine = {r.name: r for r in history if r.args.get("device_id") == dev}
        health = mine.get("get_device_health")
        if health is None:
            return ToolCall("get_device_health", {"device_id": dev})
        h = health.result
        if h.get("status") != "ok" or h.get("open_work_order"):
            continue
        est = mine.get("estimate_rul")
        if est is None:
            return ToolCall("estimate_rul", {"device_id": dev})
        e = est.result
        if e.get("status") != "ok" or not e.get("dispatch_recommended"):
            continue
        created = mine.get("create_work_order")
        if created is None:
            reason = (
                f"{h['suspected_fault']} degradation: {e['risk_within_horizon']:.0%} risk of "
                f"failure within {e['horizon_days']} days, about {e['rul_days_estimate']} "
                "days of life left."
            )
            return ToolCall(
                "create_work_order",
                {
                    "device_id": dev,
                    "priority": e["priority"],
                    "skill": h["required_skill"],
                    "reason": reason,
                    "est_rul_days": e["rul_days_estimate"],
                },
            )
        wo_id = created.result.get("work_order_id")
        if created.result.get("status") == "created" and not any(
            r.name == "assign_technician" and r.args.get("work_order_id") == wo_id for r in history
        ):
            return ToolCall("assign_technician", {"work_order_id": wo_id})
    return None


def summarize(history: Sequence[ToolRecord]) -> str:
    made = [r.result for r in history if r.name == "create_work_order"]
    created = [m for m in made if m.get("status") == "created"]
    assigned = {r.args["work_order_id"]: r.result for r in history if r.name == "assign_technician"}
    if not created:
        return "Reviewed the devices. No work orders were needed."
    lines = []
    for wo in created:
        a = assigned.get(wo["work_order_id"], {})
        lines.append(
            f"{wo['work_order_id']} {wo['device_id']} {wo['priority']} ({wo['skill']}) -> "
            f"{a.get('technician_id', 'unassigned')} on day {a.get('scheduled_day', '?')}"
        )
    return f"Created {len(created)} work order(s): " + "; ".join(lines)


def run_direct(env: DispatchEnv, device_ids: Sequence[str]) -> list[ToolRecord]:
    """Execute the plan by calling the tools directly, with no ADK in the loop."""
    tools = {t.__name__: t for t in build_tools(env)}
    history: list[ToolRecord] = []
    for _ in range(10 * max(len(device_ids), 1) + 10):
        call = plan_next(device_ids, history)
        if call is None:
            return history
        history.append(ToolRecord(call.name, call.args, tools[call.name](**call.args)))
    raise RuntimeError("planner did not terminate")


# --------------------------------------------------------------------------- ADK


def _history_from_request(llm_request: LlmRequest) -> tuple[list[str], list[ToolRecord]]:
    devices: list[str] = []
    pending: list[tuple[str, dict[str, Any]]] = []
    history: list[ToolRecord] = []
    for content in llm_request.contents:
        for part in content.parts or []:
            if part.text and not devices:
                m = re.search(r"Devices:\s*([^\n]+)", part.text)
                if m:
                    devices = [d.strip() for d in m.group(1).split(",") if d.strip()]
            if part.function_call:
                pending.append((part.function_call.name or "", dict(part.function_call.args or {})))
            if part.function_response and pending:
                name, args = pending.pop(0)
                history.append(ToolRecord(name, args, dict(part.function_response.response or {})))
    return devices, history


class PlannerLlm(BaseLlm):
    """Offline model stand-in: turns ``plan_next`` into the function calls an LLM would emit."""

    model: str = "deterministic-planner"

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"deterministic-planner"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        devices, history = _history_from_request(llm_request)
        call = plan_next(devices, history)
        if call is None:
            part = types.Part(text=summarize(history))
        else:
            part = types.Part(function_call=types.FunctionCall(name=call.name, args=call.args))
        usage = types.GenerateContentResponseUsageMetadata(
            prompt_token_count=0, candidates_token_count=0, total_token_count=0
        )
        yield LlmResponse(content=types.Content(role="model", parts=[part]), usage_metadata=usage)


def live_model_available() -> bool:
    return bool(os.environ.get("GOOGLE_API_KEY") or os.environ.get("GOOGLE_GENAI_USE_VERTEXAI"))


def build_adk_agent(env: DispatchEnv, offline: bool | None = None) -> LlmAgent:
    """Build the ADK agent. ``offline=None`` picks offline mode when no model key is set."""
    use_offline = (not live_model_available()) if offline is None else offline
    return LlmAgent(
        name="maintenance_dispatcher",
        model=PlannerLlm() if use_offline else DEFAULT_MODEL,
        description="Turns RUL predictions into prioritized, routed maintenance work orders.",
        instruction=INSTRUCTION,
        tools=build_tools(env),
    )


@dataclass
class AdkRun:
    records: list[ToolRecord] = field(default_factory=list)
    final_text: str = ""


async def run_adk_async(
    env: DispatchEnv, device_ids: Sequence[str], offline: bool | None = None
) -> AdkRun:
    agent = build_adk_agent(env, offline)
    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    session = await runner.session_service.create_session(app_name=APP_NAME, user_id="ops")
    prompt = f"Review as of day {env.as_of}.\nDevices: {', '.join(device_ids)}"
    message = types.Content(role="user", parts=[types.Part(text=prompt)])
    out = AdkRun()
    pending: dict[str, tuple[str, dict[str, Any]]] = {}
    async for event in runner.run_async(user_id="ops", session_id=session.id, new_message=message):
        for fc in event.get_function_calls():
            pending[fc.id or fc.name or ""] = (fc.name or "", dict(fc.args or {}))
        for fr in event.get_function_responses():
            name, args = pending.pop(fr.id or fr.name or "", (fr.name or "", {}))
            out.records.append(ToolRecord(name, args, dict(fr.response or {})))
        if event.is_final_response() and event.content and event.content.parts:
            out.final_text = "".join(p.text or "" for p in event.content.parts)
    return out


def run_adk(env: DispatchEnv, device_ids: Sequence[str], offline: bool | None = None) -> AdkRun:
    return asyncio.run(run_adk_async(env, device_ids, offline))
