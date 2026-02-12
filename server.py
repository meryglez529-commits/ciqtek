"""
国仪量子智能客服系统 - 主服务
FastAPI + SSE 流式响应
"""
import json
import uuid
import asyncio
import logging
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

import config
import router
import knowledge
import llm_client
import prompts
import product_catalog
import lead_strategy
import question_analytics
import dialog_planner
from session_manager import session_mgr

app = FastAPI(title="CIQTEK Smart Customer Service", version="1.0")
app.mount("/static", StaticFiles(directory="static"), name="static")


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """主聊天接口，返回 SSE 流"""
    session_id = req.session_id or str(uuid.uuid4())
    session = session_mgr.get_or_create(session_id)
    message = req.message.strip()

    if not message:
        return {"error": "消息不能为空"}

    # 记录用户消息
    session.add_user_message(message)

    # 提取联系信息（每条消息都检查）
    contact = lead_strategy.extract_contact_info(message)
    if contact:
        session.set_contact(contact)

    # 路由分类（传入 session 做上下文感知，lead_prompted 来自上一轮）
    route_result = await router.route(message, session.get_recent_history(), session=session)

    # 记录线上问题，用于后续高频分析和意图样本集迭代。
    try:
        question_analytics.log_question_event(
            message=message,
            session_id=session_id,
            intent=route_result.intent,
            confidence=route_result.confidence,
            product_line=route_result.product_line,
            models=route_result.models,
        )
    except Exception as exc:  # pragma: no cover
        logging.warning("question analytics log failed: %s", exc)

    # 路由完成后重置留资引导标记（本轮的处理逻辑可能再次设置它）
    session.lead_prompted = False
    session.last_intent = route_result.intent
    if route_result.product_line != router.PRODUCT_LINE_UNKNOWN:
        session.current_product_line = route_result.product_line
    session.update_models(route_result.models)

    # 根据意图分发处理
    return StreamingResponse(
        _handle_intent(session, message, route_result),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
        },
    )


def _check_lead_guidance(session, intent) -> str:
    """检查并返回留资引导文本，同时标记 session"""
    lead = lead_strategy.decide_lead_strategy(session, intent)
    guidance = lead_strategy.get_lead_guidance_text(lead, intent)
    if guidance:
        session.lead_prompted = True
    return guidance


async def _handle_intent(session, message, route_result):
    """根据意图类型分发到不同的处理逻辑"""
    intent = route_result.intent

    # 先发送路由元数据
    yield _sse_event("meta", {
        "intent": intent,
        "secondary_intents": route_result.secondary_intents,
        "tone": route_result.tone,
        "reason": route_result.reason,
        "product_line": route_result.product_line,
        "models": route_result.models,
        "confidence": route_result.confidence,
        "session_id": session.session_id,
    })

    # ---------- 留资回复（最高优先级）----------
    if intent == router.INTENT_PROVIDE_CONTACT:
        async for event in _handle_contact_response(session, message):
            yield event
        return

    # ---------- 寒暄/模糊 ----------
    if intent == router.INTENT_GREETING:
        yield _sse_event("text", prompts.GREETING_RESPONSE)
        session.add_assistant_message(prompts.GREETING_RESPONSE)
        yield _sse_event("done", {})
        return

    # ---------- 通用行政 ----------
    if intent == router.INTENT_GENERAL_ADMIN:
        yield _sse_event("text", prompts.GENERAL_ADMIN_RESPONSE)
        session.add_assistant_message(prompts.GENERAL_ADMIN_RESPONSE)
        yield _sse_event("done", {})
        return

    # ---------- 故障维修 → 转人工 ----------
    if intent == router.INTENT_FAULT_REPAIR:
        text = prompts.FAULT_RESPONSE
        guidance = _check_lead_guidance(session, intent)
        full_text = text + guidance
        yield _sse_event("text", full_text)
        session.add_assistant_message(full_text)
        yield _sse_event("done", {})
        return

    # ---------- 商务询价 → 转人工 ----------
    if intent == router.INTENT_BUSINESS_INQUIRY:
        async for event in _handle_business_inquiry(session, message, route_result):
            yield event
        return

    # ---------- 竞品相关 ----------
    if intent == router.INTENT_COMPETITOR:
        async for event in _handle_competitor(session, message, route_result):
            yield event
        return

    # ---------- 产品参数查询 ----------
    if intent == router.INTENT_PRODUCT_PARAM:
        async for event in _handle_product_param(session, message, route_result):
            yield event
        return

    # ---------- 型号对比 ----------
    if intent == router.INTENT_MODEL_COMPARE:
        async for event in _handle_model_compare(session, message, route_result):
            yield event
        return

    # ---------- 场景推荐 ----------
    if intent == router.INTENT_SCENE_RECOMMEND:
        async for event in _handle_scene_recommend(session, message, route_result):
            yield event
        return

    # ---------- 兜底 ----------
    yield _sse_event("text", prompts.GREETING_RESPONSE)
    session.add_assistant_message(prompts.GREETING_RESPONSE)
    yield _sse_event("done", {})


async def _handle_contact_response(session, message):
    """处理用户提供的联系信息"""
    # 提取联系信息并合并到 session
    contact = lead_strategy.extract_contact_info(message)
    session.set_contact(contact)

    # 用 session 的累积信息做完整性判断（多轮收集场景）
    full_contact = session.contact_info
    has_name = bool(full_contact.get("name"))
    has_phone = bool(full_contact.get("phone") or full_contact.get("email"))
    has_unit = bool(full_contact.get("unit"))

    if has_phone:
        # 有电话/邮箱，关键信息已拿到
        parts = []
        if has_name:
            parts.append(f"{full_contact['name']}")
        if has_unit:
            parts.append(f"来自{full_contact['unit']}")

        confirmation = f"已收到您的信息"
        if parts:
            confirmation = f"{'，'.join(parts)}，感谢您提供联系方式"

        text = (
            f"{confirmation}！我们的专业工程师会在 **1 个工作日内** 主动与您联系。\n\n"
        )

        if session.mentioned_models:
            text += f"您关注的产品：**{'、'.join(session.mentioned_models)}**，"
            text += "工程师会针对您的需求准备详细资料。\n\n"

        text += "在此期间如有其他问题，欢迎继续咨询！"

        # 生成留资摘要（实际项目中这里会推送到 CRM）
        summary = lead_strategy.format_lead_summary(session)
        logging.info("NEW LEAD CAPTURED | %s", summary.replace("\n", " | "))

        yield _sse_event("text", text)
        session.add_assistant_message(text)
        yield _sse_event("done", {})

    else:
        # 信息不完整，友好追问（并标记下一轮继续接收留资）
        session.lead_prompted = True

        missing = []
        if not has_name:
            missing.append("姓名")
        if not has_phone:
            missing.append("联系电话")
        if not has_unit:
            missing.append("单位")

        text = f"感谢您！为了让工程师更好地为您准备，还需要您的 **{'、'.join(missing)}**，方便提供一下吗？"
        yield _sse_event("text", text)
        session.add_assistant_message(text)
        yield _sse_event("done", {})


async def _handle_product_param(session, message, route_result):
    """处理产品参数查询"""
    product_line = route_result.product_line or session.current_product_line or "电镜"

    # 检索知识库
    results = await knowledge.search_product_params(product_line, message)

    if not results:
        text = prompts.KB_NO_RESULT_RESPONSE
        guidance = _check_lead_guidance(session, route_result.intent)
        full_text = text + guidance
        yield _sse_event("text", full_text)
        session.add_assistant_message(full_text)
        yield _sse_event("done", {})
        return

    # 组装知识库内容
    kb_text = _format_kb_results(results)

    # 流式调用 LLM
    messages = [
        {"role": "system", "content": prompts.PRODUCT_PARAM_SYSTEM},
        *session.get_recent_history(max_turns=3),
        {"role": "user", "content": prompts.PRODUCT_PARAM_USER.format(
            knowledge=kb_text, question=message
        )},
    ]

    full_response = ""
    stream = await llm_client.chat_completion(messages, stream=True)
    async for chunk in stream:
        full_response += chunk
        yield _sse_event("text_chunk", chunk)

    # 留资引导
    guidance = _check_lead_guidance(session, route_result.intent)
    if guidance:
        yield _sse_event("text_chunk", guidance)
        full_response += guidance

    session.add_assistant_message(full_response)
    yield _sse_event("done", {})


async def _handle_model_compare(session, message, route_result):
    """处理型号对比"""
    product_line = route_result.product_line or "电镜"
    models = route_result.models

    if len(models) < 2:
        # 只提取到一个型号，尝试从历史中补充
        for m in session.mentioned_models:
            if m not in models:
                models.append(m)
                break

    if len(models) < 2:
        # 还是不够，降级为参数查询
        async for event in _handle_product_param(session, message, route_result):
            yield event
        return

    # 分别检索每个型号
    comparison = await knowledge.search_for_comparison(product_line, models)

    # 合并结果
    kb_parts = []
    for model_name, results in comparison.items():
        if results:
            kb_parts.append(f"### {model_name}\n{_format_kb_results(results)}")
        else:
            kb_parts.append(f"### {model_name}\n暂无数据")
    kb_text = "\n\n".join(kb_parts)

    messages = [
        {"role": "system", "content": prompts.MODEL_COMPARE_SYSTEM},
        {"role": "user", "content": prompts.MODEL_COMPARE_USER.format(
            knowledge=kb_text, question=message
        )},
    ]

    full_response = ""
    stream = await llm_client.chat_completion(messages, stream=True)
    async for chunk in stream:
        full_response += chunk
        yield _sse_event("text_chunk", chunk)

    guidance = _check_lead_guidance(session, route_result.intent)
    if guidance:
        yield _sse_event("text_chunk", guidance)
        full_response += guidance

    session.add_assistant_message(full_response)
    yield _sse_event("done", {})


async def _handle_scene_recommend(session, message, route_result):
    """处理场景推荐"""
    product_line = route_result.product_line or "电镜"

    results = await knowledge.search_product_params(product_line, message)

    if not results:
        # 没有知识库结果，用产品目录做基本推荐
        overview = product_catalog.get_product_overview(product_line)
        text = f"根据您的需求，以下是我们的产品线供您参考：\n\n{overview}"
        guidance = _check_lead_guidance(session, route_result.intent)
        full_text = text + guidance
        yield _sse_event("text", full_text)
        session.add_assistant_message(full_text)
        yield _sse_event("done", {})
        return

    kb_text = _format_kb_results(results)

    messages = [
        {"role": "system", "content": prompts.SCENE_RECOMMEND_SYSTEM},
        {"role": "user", "content": prompts.SCENE_RECOMMEND_USER.format(
            knowledge=kb_text, question=message
        )},
    ]

    full_response = ""
    stream = await llm_client.chat_completion(messages, stream=True)
    async for chunk in stream:
        full_response += chunk
        yield _sse_event("text_chunk", chunk)

    guidance = _check_lead_guidance(session, route_result.intent)
    if guidance:
        yield _sse_event("text_chunk", guidance)
        full_response += guidance

    session.add_assistant_message(full_response)
    yield _sse_event("done", {})


async def _handle_competitor(session, message, route_result):
    """处理竞品相关问题"""
    product_line = route_result.product_line or "电镜"

    # 搜索自家产品资料
    results = await knowledge.search_product_params(product_line, message)
    kb_text = _format_kb_results(results) if results else "暂无检索到相关产品资料。"

    messages = [
        {"role": "system", "content": prompts.COMPETITOR_SYSTEM},
        {"role": "user", "content": prompts.COMPETITOR_USER.format(
            knowledge=kb_text, question=message
        )},
    ]

    full_response = ""
    stream = await llm_client.chat_completion(messages, stream=True)
    async for chunk in stream:
        full_response += chunk
        yield _sse_event("text_chunk", chunk)

    # 竞品场景必须强引导留资
    guidance = _check_lead_guidance(session, route_result.intent)
    if guidance:
        yield _sse_event("text_chunk", guidance)
        full_response += guidance

    session.add_assistant_message(full_response)
    yield _sse_event("done", {})


async def _handle_business_inquiry(session, message, route_result):
    """
    处理商务询价（单次 LLM 调用，Memory Map 注入版）。
    LLM 本身带有产品地图和沟通准则，一次调用即可生成顾问式回复。
    留资强度仍由 dialog_planner 的 lead_signal_score 动态决定。
    """
    text = prompts.BUSINESS_RESPONSE
    plan = None

    # 1) 单次 LLM 调用生成顾问式回复（Memory Map 已在 system prompt 内）
    try:
        llm_text = await llm_client.chat_completion(
            [
                {"role": "system", "content": prompts.BUSINESS_CONSULTANT_SYSTEM},
                *session.get_recent_history(max_turns=3),
                {"role": "user", "content": prompts.BUSINESS_CONSULTANT_USER.format(
                    question=message,
                )},
            ],
            temperature=0.25,
            max_tokens=360,
            stream=False,
        )
        if isinstance(llm_text, str) and llm_text.strip():
            text = llm_text.strip()
    except Exception as exc:  # pragma: no cover
        logging.warning("business consultant generation failed: %s", exc)

    # 2) 后台异步规划（仅取 lead_signal_score，不生成回复内容）
    try:
        plan = await dialog_planner.plan_dialogue_turn(
            message=message,
            history=session.get_recent_history(max_turns=4),
            primary_intent=route_result.intent,
            secondary_intents=route_result.secondary_intents,
            tone_hint=route_result.tone,
        )
    except Exception:  # pragma: no cover
        pass

    # 3) 动态留资强度
    score = plan.lead_signal_score if plan else None
    strategy = lead_strategy.decide_lead_strategy_with_signal(session, route_result.intent, score)
    guidance = lead_strategy.get_lead_guidance_text(strategy, route_result.intent)
    if guidance:
        session.lead_prompted = True

    full_text = text + guidance
    yield _sse_event("text", full_text)
    session.add_assistant_message(full_text)
    yield _sse_event("done", {})


def _format_kb_results(results: list[dict]) -> str:
    """将知识库检索结果格式化为文本"""
    parts = []
    for r in results:
        text = r["q"]
        if r.get("a"):
            text += "\n" + r["a"]
        parts.append(f"[来源: {r['source']}, 相似度: {r['score']:.2f}]\n{text}")
    return "\n\n---\n\n".join(parts)


def _sse_event(event_type: str, data) -> str:
    """构造 SSE 事件"""
    if isinstance(data, str):
        payload = json.dumps({"type": event_type, "content": data}, ensure_ascii=False)
    else:
        payload = json.dumps({"type": event_type, **data}, ensure_ascii=False)
    return f"data: {payload}\n\n"


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.SERVER_HOST, port=config.SERVER_PORT)
