"""
留资策略器
决定何时、如何引导用户留下联系方式
"""
import re
import config
from session_manager import SessionState
from router import (
    INTENT_COMPETITOR, INTENT_BUSINESS_INQUIRY,
    INTENT_FAULT_REPAIR, INTENT_PRODUCT_PARAM,
    INTENT_MODEL_COMPARE, INTENT_SCENE_RECOMMEND,
)

# 留资引导强度
LEAD_NONE = None
LEAD_SOFT = "soft"             # 轻度引导：在回答末尾附一句
LEAD_STRONG = "strong"         # 强引导：明确要联系方式
LEAD_HUMAN = "human_handoff"   # 转人工：故障/复杂问题


def decide_lead_strategy(session: SessionState, intent: str) -> str | None:
    """
    根据会话状态和当前意图，决定留资策略
    返回: None / "soft" / "strong" / "human_handoff"
    """
    # 已经留过资了，不再打扰
    if session.has_left_contact:
        return LEAD_NONE

    # 竞品/询价 → 强引导（最高优先级留资场景）
    if intent == INTENT_COMPETITOR:
        return LEAD_STRONG

    if intent == INTENT_BUSINESS_INQUIRY:
        return LEAD_STRONG

    # 故障维修 → 转人工
    if intent == INTENT_FAULT_REPAIR:
        return LEAD_HUMAN

    # 技术问题 → 聊了几轮后轻度引导
    if intent in (INTENT_PRODUCT_PARAM, INTENT_MODEL_COMPARE, INTENT_SCENE_RECOMMEND):
        if session.turn_count >= config.LEAD_GUIDE_AFTER_TURNS:
            return LEAD_SOFT
        return LEAD_NONE

    return LEAD_NONE


def decide_lead_strategy_with_signal(
    session: SessionState,
    intent: str,
    lead_signal_score: float | None,
) -> str | None:
    """
    基于线索信号分数的动态留资策略（不做首轮保护）。
    用于 L3 planner 场景，特别是商务咨询意图。
    """
    if session.has_left_contact:
        return LEAD_NONE

    # 故障场景依然保持人工优先，不受分数影响。
    if intent == INTENT_FAULT_REPAIR:
        return LEAD_HUMAN

    # 商务场景根据信号分数动态控制留资强度。
    if intent == INTENT_BUSINESS_INQUIRY:
        score = 0.55 if lead_signal_score is None else max(0.0, min(1.0, lead_signal_score))
        if score < 0.45:
            return LEAD_NONE
        if score < 0.70:
            return LEAD_SOFT
        return LEAD_STRONG

    # 竞品场景维持高优先强引导。
    if intent == INTENT_COMPETITOR:
        return LEAD_STRONG

    # 其他意图沿用既有策略。
    return decide_lead_strategy(session, intent)


def get_lead_guidance_text(strategy: str, intent: str) -> str:
    """根据策略生成留资引导话术"""
    if strategy == LEAD_STRONG and intent == INTENT_COMPETITOR:
        return (
            "\n\n---\n"
            "💡 建议您用实际样品做个对比测试，数据最有说服力。"
            "我可以帮您安排**免费试样服务**，"
            "方便留下您的**姓名、单位和联系电话**吗？"
        )

    if strategy == LEAD_STRONG and intent == INTENT_BUSINESS_INQUIRY:
        return (
            "\n\n---\n"
            "💡 具体价格会根据配置有所不同，为了给您一份精准的报价方案，"
            "方便留下您的**姓名、单位和联系电话**吗？我们的销售工程师会尽快与您联系。"
        )

    if strategy == LEAD_HUMAN:
        return (
            "\n\n---\n"
            f"🔧 这个问题需要我们的技术工程师为您专项排查。"
            f"您可以拨打售后热线 **{config.SALES_PHONE}**，"
            f"或留下您的**姓名、单位、联系电话和设备所在地址**，"
            f"我们会安排工程师主动联系您。"
        )

    if strategy == LEAD_SOFT:
        return (
            "\n\n---\n"
            "💡 如果您需要更详细的技术交流或现场演示，"
            "欢迎留下联系方式，我帮您对接专属的应用工程师。"
        )

    return ""


def get_lead_guidance_text_by_strength(lead_strength: str) -> str:
    """
    统一主流程用：根据 LLM 输出的 lead_strength 返回留资话术。
    lead_strength 为 "none" | "soft" | "strong"。
    """
    if lead_strength == "strong":
        return (
            "\n\n---\n"
            "💡 具体价格会根据配置有所不同，为了给您一份精准的报价方案，"
            "方便留下您的**姓名、单位和联系电话**吗？我们的销售工程师会尽快与您联系。"
        )
    if lead_strength == "soft":
        return (
            "\n\n---\n"
            "💡 如果您需要更详细的技术交流或现场演示，"
            "欢迎留下联系方式，我帮您对接专属的应用工程师。"
        )
    return ""


def extract_contact_info(message: str) -> dict:
    """从用户消息中提取联系信息"""
    info = {}

    # 手机号
    phone_match = re.search(r"1[3-9]\d{9}", message)
    if phone_match:
        info["phone"] = phone_match.group()

    # 邮箱
    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", message)
    if email_match:
        info["email"] = email_match.group()

    # 姓名（支持多种格式，遇中文标点截断，限制长度）
    _name_chars = r"[^\s，,。.！!？?：:；;、]"
    name_patterns = [
        rf"姓名[：:]\s*({_name_chars}{{1,5}})",
        rf"我叫\s*({_name_chars}{{2,5}})",
        rf"我是\s*({_name_chars}{{2,5}})",
        rf"名字[：:]\s*({_name_chars}{{1,5}})",
    ]
    for pattern in name_patterns:
        m = re.search(pattern, message)
        if m:
            info["name"] = m.group(1)
            break

    # 单位
    unit_patterns = [
        r"(?:单位|学校|公司|地址)[：:]\s*(.+?)(?:\s|$|电话|手机|姓名|名字)",
        r"(?:来自|在)\s*(.+?(?:大学|研究所|研究院|公司|集团|实验室|学院|中心))",
    ]
    for pattern in unit_patterns:
        m = re.search(pattern, message)
        if m:
            info["unit"] = m.group(1).strip()
            break

    return info


def format_lead_summary(session) -> str:
    """生成留资摘要（用于推送给销售）"""
    contact = session.contact_info
    lines = ["[新线索摘要]"]

    if contact.get("name"):
        lines.append(f"  姓名：{contact['name']}")
    if contact.get("unit"):
        lines.append(f"  单位：{contact['unit']}")
    if contact.get("phone"):
        lines.append(f"  电话：{contact['phone']}")
    if contact.get("email"):
        lines.append(f"  邮箱：{contact['email']}")

    if session.mentioned_models:
        lines.append(f"  感兴趣的型号：{', '.join(session.mentioned_models)}")
    if session.current_product_line:
        lines.append(f"  产品线：{session.current_product_line}")
    if session.last_intent:
        lines.append(f"  咨询类型：{session.last_intent}")

    return "\n".join(lines)
