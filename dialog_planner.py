"""
Dialog planner for high-ticket B2B conversations.

L3-style "think first, then respond":
- Hidden planning output (structured JSON)
- Visible response generated from plan
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict

import llm_client


SPIN_STAGES = {"S", "P", "I", "N"}


@dataclass
class DialoguePlan:
    spin_stage: str
    user_goal: str
    next_best_action: str
    value_hook: str
    lead_signal_score: float
    consultative_tone: str
    clarifying_question: str
    plan_reason: str


def _extract_json_payload(text: str) -> dict | None:
    text = (text or "").strip()
    if not text:
        return None

    block_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if block_match:
        text = block_match.group(1)

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None

    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def _to_float(value, default: float = 0.5) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, score))


def fallback_plan(message: str, primary_intent: str, tone: str | None = None) -> DialoguePlan:
    """
    Heuristic fallback when planner LLM is unavailable.
    """
    msg = message or ""
    if any(x in msg for x in ["预算", "交付", "报价", "多少钱", "采购", "下单"]):
        spin_stage = "P"
        action = "suggest_solution_then_soft_lead"
    elif any(x in msg for x in ["比较", "差异", "优势", "为什么"]):
        spin_stage = "I"
        action = "explain_implication_then_offer_demo"
    else:
        spin_stage = "S"
        action = "ask_clarifying_question"

    question = "方便补充一下您的样品类型、目标分辨率和预算区间吗？我可以先给您一版更贴近场景的建议。"
    if primary_intent != "business_inquiry":
        question = "方便补充一下您的具体应用场景和最关注的指标吗？我可先给您做初步建议。"

    return DialoguePlan(
        spin_stage=spin_stage,
        user_goal=primary_intent,
        next_best_action=action,
        value_hook="先明确关键约束，可避免配置走弯路和重复投入。",
        lead_signal_score=0.55,
        consultative_tone=tone or "consultative",
        clarifying_question=question,
        plan_reason="fallback plan",
    )


async def plan_dialogue_turn(
    *,
    message: str,
    history: list[dict],
    primary_intent: str,
    secondary_intents: list[str] | None,
    tone_hint: str | None,
) -> DialoguePlan:
    """
    Produce a hidden planning object for response generation.
    """
    recent = history[-4:] if history else []
    history_text = "\n".join(f"- {x.get('role')}: {x.get('content')}" for x in recent) or "- 无"
    secondary = secondary_intents or []

    planner_prompt = f"""你是B2B高客单价设备销售规划器。请输出严格JSON，不要输出其他内容。

用户消息: "{message}"
主意图: {primary_intent}
次意图: {secondary}
语气偏好: {tone_hint or "consultative"}
最近对话:
{history_text}

目标:
1) 判断当前SPIN阶段: S/P/I/N
2) 决定下一步动作: ask_clarifying_question / suggest_solution_then_soft_lead / offer_demo_then_lead / answer_directly
3) 给一个价值钩子(value_hook)
4) 给线索信号分数(0~1)
5) 给一个本轮最关键澄清问题(clarifying_question)

输出JSON格式:
{{
  "spin_stage":"S",
  "user_goal":"生命科学电镜选型+预算评估",
  "next_best_action":"ask_clarifying_question",
  "value_hook":"避免错误配置导致重复投入",
  "lead_signal_score":0.62,
  "consultative_tone":"consultative",
  "clarifying_question":"请问您主要样品类型是什么？",
  "plan_reason":"一句话说明"
}}"""

    try:
        raw = await llm_client.chat_completion(
            messages=[
                {"role": "system", "content": "你是严谨的JSON规划器。"},
                {"role": "user", "content": planner_prompt},
            ],
            temperature=0.1,
            max_tokens=260,
            stream=False,
        )
        payload = _extract_json_payload(raw if isinstance(raw, str) else "")
        if not payload:
            return fallback_plan(message, primary_intent, tone_hint)

        spin_stage = str(payload.get("spin_stage", "S")).strip().upper()
        if spin_stage not in SPIN_STAGES:
            spin_stage = "S"

        return DialoguePlan(
            spin_stage=spin_stage,
            user_goal=str(payload.get("user_goal", primary_intent))[:80],
            next_best_action=str(payload.get("next_best_action", "ask_clarifying_question"))[:64],
            value_hook=str(payload.get("value_hook", "先明确需求再给配置建议。"))[:120],
            lead_signal_score=_to_float(payload.get("lead_signal_score", 0.55)),
            consultative_tone=str(payload.get("consultative_tone", tone_hint or "consultative"))[:32],
            clarifying_question=str(payload.get("clarifying_question", ""))[:140],
            plan_reason=str(payload.get("plan_reason", ""))[:140],
        )
    except Exception:
        return fallback_plan(message, primary_intent, tone_hint)


def plan_to_json(plan: DialoguePlan) -> str:
    return json.dumps(asdict(plan), ensure_ascii=False)
