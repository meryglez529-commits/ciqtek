"""
意图路由分类器
优先用关键词规则（快），兜底用 LLM（准）
"""
import json
import re
from pathlib import Path
import logging

import llm_client
from intent_matcher import IntentMatcher

# ============================================================
# 意图类型定义
# ============================================================
INTENT_PRODUCT_PARAM = "product_param"       # 产品参数查询
INTENT_MODEL_COMPARE = "model_compare"       # 型号对比
INTENT_SCENE_RECOMMEND = "scene_recommend"   # 场景推荐
INTENT_FAULT_REPAIR = "fault_repair"         # 故障维修
INTENT_BUSINESS_INQUIRY = "business_inquiry" # 商务询价
INTENT_COMPETITOR = "competitor"             # 竞品相关
INTENT_GENERAL_ADMIN = "general_admin"       # 通用行政
INTENT_GREETING = "greeting"                 # 寒暄/模糊

# ============================================================
# 产品线定义（与 config.KNOWLEDGE_BASES 的 key 一致）
# ============================================================
PRODUCT_LINE_SEM = "电镜"
PRODUCT_LINE_UNKNOWN = "未知"

# 非电镜产品线关键词（用于 _detect_product_line，按优先级顺序）
PRODUCT_LINE_KEYWORDS = [
    ("自旋共振", ["自旋共振", "epr", "esr", "顺磁共振", "电子顺磁"]),
    ("气体吸附", ["气体吸附", "v-sorb", "比表面", "孔径", "吸附仪", "bet", "climber"]),
    ("量子传感", ["量子传感", "qdm", "量子钻石", "单自旋", "nv色心", "磁力显微镜"]),
    ("石油勘探", ["石油勘探", "测井", "随钻", "核磁测井"]),
    ("微弱信号测量", ["微弱信号", "锁相", "微弱信号测量"]),
]

# ============================================================
# 关键词规则（按优先级排列）
# ============================================================

# 竞品品牌关键词
COMPETITOR_KEYWORDS = [
    "蔡司", "zeiss", "日立", "hitachi", "赛默飞", "thermo",
    "捷欧", "jeol", "布鲁克", "bruker", "quantum design",
    "牛津", "oxford", "飞纳", "phenom", "泰思肯", "tescan",
]

# 商务关键词
BUSINESS_KEYWORDS = [
    "多少钱", "价格", "报价", "询价", "预算", "采购",
    "怎么买", "折扣", "招投标", "现货", "交期", "付款",
    "购买", "想买", "订货", "下单", "交付周期", "质保", "保修",
    "预约", "参观", "试用", "试样", "购置", "商务信息",
]

# 故障维修关键词
FAULT_KEYWORDS = [
    "故障", "报错", "坏了", "维修", "维保", "报修",
    "无法开机", "不工作", "异常", "漂移", "噪声大",
    "真空抽不上", "图像模糊", "信号弱", "死机",
]

# 通用行政关键词
ADMIN_KEYWORDS = [
    "地址", "在哪", "电话", "联系方式", "官网", "售后热线",
    "投诉", "人工客服", "工作时间", "老板", "负责人", "哪个区",
    "办事处", "分公司", "驻点", "联系", "邮箱",
]

# 寒暄关键词
GREETING_KEYWORDS = [
    "你好", "您好", "hi", "hello", "在吗", "你是谁",
    "谢谢", "再见", "拜拜",
    "笑话", "乱码", "免费的量子物理", "会爆炸",
]

# 电镜产品型号正则（只匹配英文字母+数字，不匹配中文）
SEM_MODEL_PATTERN = re.compile(
    r"(SEM\s*\d{4}[A-Za-z]*|DB\s*\d{3}[A-Za-z]*|HEM\s*\d{4}[A-Za-z]*|TH-F\d{3}[A-Za-z]*)",
    re.IGNORECASE,
)

# 对比关键词
COMPARE_KEYWORDS = ["区别", "对比", "比较", "差异", "不同", "哪个好", "和.*比"]

# 场景/推荐关键词
SCENE_KEYWORDS = [
    "推荐", "建议", "适合", "选哪", "用什么",
    "观察", "分析", "检测", "测量", "成像",
    "应用", "应用案例", "场景", "起到什么作用",
]

# 参数关键词
PARAM_KEYWORDS = [
    "分辨率", "放大倍数", "加速电压", "参数", "规格", "配置",
    "真空度", "样品台", "探测器", "技术指标", "性能",
    "精度", "稳定性", "灵敏度", "微波频率", "时间分辨率",
    "选配", "怎么设置", "怎么设计", "支持",
    "减薄", "制样", "样本制备", "前处理",
]


# 留资回复意图
INTENT_PROVIDE_CONTACT = "provide_contact"

# 统一主流程（认知图 + 单 LLM + 按需知识库）
INTENT_UNIFIED = "unified"

# 需要留资引导的意图集合
LEAD_TRIGGERING_INTENTS = {
    INTENT_COMPETITOR, INTENT_BUSINESS_INQUIRY, INTENT_FAULT_REPAIR,
}

# Embedding matcher settings
EMBED_TOP_K = 5
EMBED_MIN_SIMILARITY = 0.18
EMBED_MIN_CONFIDENCE = 0.58

_intent_matcher: IntentMatcher | None = None
logger = logging.getLogger(__name__)


class RouteResult:
    """路由结果"""
    def __init__(self, intent: str, product_line: str = PRODUCT_LINE_UNKNOWN,
                 models: list[str] = None, confidence: str = "rule",
                 secondary_intents: list[str] = None, tone: str | None = None,
                 reason: str | None = None):
        self.intent = intent
        self.product_line = product_line
        self.models = models or []
        self.confidence = confidence  # "rule" | "embedding" | "llm"
        self.secondary_intents = secondary_intents or []
        self.tone = tone
        self.reason = reason

    def __repr__(self):
        return (
            f"RouteResult(intent={self.intent}, line={self.product_line}, models={self.models}, "
            f"secondary={self.secondary_intents}, tone={self.tone})"
        )


def _match_keywords(text: str, keywords: list[str]) -> bool:
    """检查文本是否包含任何关键词"""
    text_lower = text.lower()
    for kw in keywords:
        if kw.lower() in text_lower:
            return True
    return False


def _extract_models(text: str) -> list[str]:
    """从文本中提取产品型号"""
    matches = SEM_MODEL_PATTERN.findall(text)
    return [m.upper().replace(" ", "") for m in matches]


def _get_intent_matcher() -> IntentMatcher:
    global _intent_matcher
    if _intent_matcher is None:
        examples_path = Path(__file__).with_name("intent_examples.json")
        _intent_matcher = IntentMatcher(examples_path)
    elif _intent_matcher.ensure_latest():
        logger.info("Intent examples hot reloaded from %s", _intent_matcher.examples_path)
    return _intent_matcher


def route_by_hard_rules(message: str) -> RouteResult | None:
    """
    硬规则：仅保留高确定性场景，避免过度依赖关键词穷举。
    """
    models = _extract_models(message)
    product_line = _detect_product_line(message, models)

    # 竞品品牌命中属于高确定性信号，直接拦截。
    if _match_keywords(message, COMPETITOR_KEYWORDS):
        return RouteResult(INTENT_COMPETITOR, product_line, models)

    # 故障报修同样需要优先拦截，后续会触发转人工引导。
    if _match_keywords(message, FAULT_KEYWORDS):
        return RouteResult(INTENT_FAULT_REPAIR, product_line, models)

    return None


def route_by_embedding(message: str) -> RouteResult | None:
    """
    本地 embedding-like 语义匹配（Top-K 投票 + 阈值）。
    命中后直接返回，未达阈值则交给 LLM 兜底。
    """
    matcher = _get_intent_matcher()
    matched = matcher.match(
        message,
        top_k=EMBED_TOP_K,
        min_similarity=EMBED_MIN_SIMILARITY,
        min_confidence=EMBED_MIN_CONFIDENCE,
    )
    if not matched:
        return None

    top3 = matched.top_examples[:3]
    logger.info(
        "Intent embedding matched: intent=%s confidence=%.3f best_similarity=%.3f top3=%s",
        matched.intent,
        matched.confidence,
        matched.best_similarity,
        [{"intent": i, "example": ex, "sim": round(sim, 3)} for i, ex, sim in top3],
    )

    models = _extract_models(message)
    product_line = _detect_product_line(message, models)
    return RouteResult(
        intent=matched.intent,
        product_line=product_line,
        models=models,
        confidence="embedding",
    )


def _looks_like_technical_query(text: str) -> bool:
    """粗判技术细节问法，用于降低规则漏判率。"""
    question_signals = ["吗", "如何", "怎么", "多少", "是否", "能否", "哪些", "有什么"]
    technical_signals = [
        "参数", "规格", "配置", "分辨率", "探测器", "真空", "精度", "稳定性",
        "灵敏度", "频率", "分辨", "支持", "选配", "设置", "设计",
        "减薄", "制样", "样本制备", "前处理",
    ]
    return _match_keywords(text, question_signals) and _match_keywords(text, technical_signals)


def _looks_like_admin_query(text: str) -> bool:
    """识别行政/联系类问句，避免被参数或语义匹配误判。"""
    if _match_keywords(text, ADMIN_KEYWORDS):
        return True

    admin_patterns = [
        r"(如何|怎么).*(联系).*(工程师|销售|客服)",
        r"(联系).*(工程师|销售|客服)",
        r"(有|在).*(办事处|分公司|驻点)",
    ]
    return any(re.search(p, text, re.IGNORECASE) for p in admin_patterns)


def _allow_embedding_intent(message: str, intent: str) -> bool:
    """
    对 embedding 结果做护栏校验。
    命中明显不一致时转给 LLM,降低误判扩散。
    """
    if intent == INTENT_SCENE_RECOMMEND:
        return _match_keywords(message, SCENE_KEYWORDS)
    if intent == INTENT_BUSINESS_INQUIRY:
        return _match_keywords(message, BUSINESS_KEYWORDS)
    if intent == INTENT_GENERAL_ADMIN:
        return _looks_like_admin_query(message)
    if intent == INTENT_GREETING:
        return _match_keywords(message, GREETING_KEYWORDS)
    return True


def _detect_product_line(text: str, models: list[str]) -> str:
    """检测产品线（与 config.KNOWLEDGE_BASES 的 key 一致）"""
    # 如果提取到了电镜型号（SEM/DB/HEM/TH-F），判定为电镜
    if models:
        return PRODUCT_LINE_SEM

    sem_keywords = [
        "电镜", "扫描电子显微镜", "sem", "fib", "双束",
        "场发射", "钨灯丝", "样品形貌", "微观结构",
    ]
    if _match_keywords(text, sem_keywords):
        return PRODUCT_LINE_SEM

    # 气体吸附、量子传感、自旋共振、石油勘探、微弱信号测量（按顺序匹配）
    for product_line, keywords in PRODUCT_LINE_KEYWORDS:
        if _match_keywords(text, keywords):
            return product_line

    return PRODUCT_LINE_UNKNOWN


def get_product_line_for_speculative(message: str) -> str:
    """供推测性知识库检索使用：仅根据消息推断产品线，不依赖型号。"""
    return _detect_product_line(message, [])


async def route(message: str, history: list[dict] = None, session=None) -> RouteResult:
    """
    主路由：仅做留资回复识别 + 竞品/故障硬规则，其余走统一主流程（unified）。
    """
    contact_result = check_contact_response(message, session)
    if contact_result:
        return contact_result

    hard_result = route_by_hard_rules(message)
    if hard_result:
        return hard_result

    # 其余全部进入统一主流程（认知图 + 单 LLM + 按需知识库）
    return RouteResult(INTENT_UNIFIED, PRODUCT_LINE_UNKNOWN, [], confidence="unified")


def route_by_rules(message: str) -> RouteResult | None:
    """
    基于规则的快速路由（<10ms）
    返回 None 表示规则无法判定，需要走 LLM
    """
    models = _extract_models(message)
    product_line = _detect_product_line(message, models)

    # 优先级 1：竞品拦截
    if _match_keywords(message, COMPETITOR_KEYWORDS):
        return RouteResult(INTENT_COMPETITOR, product_line, models)

    # 优先级 2：商务询价
    if _match_keywords(message, BUSINESS_KEYWORDS):
        return RouteResult(INTENT_BUSINESS_INQUIRY, product_line, models)

    # 优先级 3：故障维修
    if _match_keywords(message, FAULT_KEYWORDS):
        return RouteResult(INTENT_FAULT_REPAIR, product_line, models)

    # 优先级 3.5：两个以上型号 → 型号对比（必须在行政之前，防止"差异在哪"被"在哪"抢走）
    if len(models) >= 2:
        return RouteResult(INTENT_MODEL_COMPARE, product_line, models)

    # 优先级 4：通用行政
    if _looks_like_admin_query(message):
        return RouteResult(INTENT_GENERAL_ADMIN, product_line, models)

    # 优先级 5：寒暄
    if _match_keywords(message, GREETING_KEYWORDS) and len(message) < 20:
        return RouteResult(INTENT_GREETING, product_line, models)

    # 优先级 6：型号对比（包含两个型号 + 对比词）
    if len(models) >= 2 or any(re.search(kw, message) for kw in COMPARE_KEYWORDS):
        if len(models) >= 2:
            return RouteResult(INTENT_MODEL_COMPARE, product_line, models)

    # 优先级 7：参数查询（有型号 + 参数关键词）
    if models and _match_keywords(message, PARAM_KEYWORDS):
        return RouteResult(INTENT_PRODUCT_PARAM, product_line, models)

    # 优先级 8：有具体型号但没匹配上面的，默认参数查询
    if models:
        return RouteResult(INTENT_PRODUCT_PARAM, product_line, models)

    # 优先级 9：非型号技术问句（如“有哪些选配”）直接归到参数类
    if _match_keywords(message, PARAM_KEYWORDS):
        return RouteResult(INTENT_PRODUCT_PARAM, product_line, models)

    # 优先级 10：场景推荐（当前仅电镜产品线，未识别时默认归电镜）
    if _match_keywords(message, SCENE_KEYWORDS):
        effective_line = product_line if product_line != PRODUCT_LINE_UNKNOWN else PRODUCT_LINE_SEM
        return RouteResult(INTENT_SCENE_RECOMMEND, effective_line, models)

    # 优先级 11：技术细节问法（无型号也尽量路由到参数类）
    if _looks_like_technical_query(message):
        return RouteResult(INTENT_PRODUCT_PARAM, product_line, models)

    # 规则无法判定
    return None


def _extract_json_payload(text: str) -> dict | None:
    """尽量从 LLM 文本中提取 JSON 对象。"""
    text = (text or "").strip()
    if not text:
        return None

    # 兼容 ```json ... ``` 代码块
    block_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if block_match:
        text = block_match.group(1)

    # 截取首个 JSON 对象
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None

    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


async def route_by_llm_structured(message: str, history: list[dict] = None) -> RouteResult | None:
    """
    LLM 主路由：输出结构化 JSON（主意图 + 次意图 + 语气）。
    """
    categories = [
        INTENT_PRODUCT_PARAM, INTENT_MODEL_COMPARE, INTENT_SCENE_RECOMMEND,
        INTENT_FAULT_REPAIR, INTENT_BUSINESS_INQUIRY, INTENT_COMPETITOR,
        INTENT_GENERAL_ADMIN, INTENT_GREETING,
    ]
    history_text = ""
    if history:
        recent = history[-4:]
        history_text = "\n".join(f"- {x.get('role')}: {x.get('content')}" for x in recent)

    prompt = f"""你是客服意图规划器。请输出严格 JSON，不要输出其他内容。

用户消息："{message}"
最近对话（可能为空）：
{history_text or "- 无"}

可选 primary_intent（八选一）：
{", ".join(categories)}

要求：
1) 必须给出 primary_intent。
2) secondary_intents 可选，最多2个，且不能重复 primary_intent。
3) 如果是复合意图（例如“想买 + 生命科学场景”），primary_intent 应为 business_inquiry，secondary_intents 可包含 scene_recommend 或 product_param。
4) tone 只能是：consultative / concise / supportive。
5) 仅输出如下 JSON 结构：
{{
  "primary_intent": "business_inquiry",
  "secondary_intents": ["scene_recommend"],
  "tone": "consultative",
  "reason": "一句话解释"
}}"""

    raw = await llm_client.chat_completion(
        messages=[
            {"role": "system", "content": "你是严谨的 JSON 输出器。"},
            {"role": "user", "content": prompt},
        ],
        model=None,
        temperature=0.1,
        max_tokens=220,
        stream=False,
    )
    payload = _extract_json_payload(raw if isinstance(raw, str) else "")
    if not payload:
        return None

    primary = payload.get("primary_intent")
    if primary not in categories:
        return None

    secondary = payload.get("secondary_intents") or []
    if not isinstance(secondary, list):
        secondary = []
    secondary = [x for x in secondary if x in categories and x != primary]
    secondary = secondary[:2]

    tone = payload.get("tone")
    if tone not in {"consultative", "concise", "supportive"}:
        tone = "consultative"

    models = _extract_models(message)
    product_line = _detect_product_line(message, models)
    return RouteResult(
        intent=primary,
        product_line=product_line,
        models=models,
        confidence="llm",
        secondary_intents=secondary,
        tone=tone,
        reason=str(payload.get("reason", ""))[:120] or None,
    )


async def route_by_llm(message: str, history: list[dict] = None) -> RouteResult:
    """
    基于 LLM 的路由（兜底，~1s）
    """
    categories = [
        INTENT_PRODUCT_PARAM, INTENT_MODEL_COMPARE, INTENT_SCENE_RECOMMEND,
        INTENT_FAULT_REPAIR, INTENT_BUSINESS_INQUIRY, INTENT_COMPETITOR,
        INTENT_GENERAL_ADMIN, INTENT_GREETING,
    ]

    prompt = f"""你是客服意图分类器。请将用户消息严格归类到一个且仅一个类别。

用户消息："{message}"

可选类别：
- product_param：询问产品技术参数、规格、配置
- model_compare：对比两个或多个产品型号
- scene_recommend：描述应用场景，寻求设备推荐
- fault_repair：设备故障、维修、报修
- business_inquiry：价格、报价、采购、招投标
- competitor：提到竞品品牌或竞品对比
- general_admin：公司地址、电话、售后热线等行政信息
- greeting：打招呼、寒暄、模糊意图

判定规则（非常重要）：
1) 只要涉及购买、报价、订货、交付、质保、预约参观、销售咨询，一律优先归为 business_inquiry。
2) 只有明确在问地址/电话/官网/工作时间/投诉/人工客服，才归为 general_admin。
3) 询问技术能力、参数、功能、是否支持、如何设置等，归为 product_param。
4) 描述应用场景并寻求推荐，归为 scene_recommend。
5) 提到竞品品牌（如蔡司/日立/赛默飞/Bruker/Zeiss）时归为 competitor。
6) 打招呼、闲聊、乱码、与业务无关的开放问题，归为 greeting。

示例：
- "我想购买你们公司的产品，可以介绍下吗" -> business_inquiry
- "现在订货SEM5000，交付周期多久" -> business_inquiry
- "你们公司地址和电话" -> general_admin
- "SEM3200分辨率能到多少" -> product_param
- "对比蔡司你们优势是什么" -> competitor
- "我想测纳米材料，推荐哪款仪器" -> scene_recommend
- "你是谁" -> greeting
- "sdjflksjdflksj" -> greeting

只输出类别名称（八选一），不要输出其他内容。"""

    intent = await llm_client.classify(prompt, categories)

    # 尝试提取型号和产品线
    models = _extract_models(message)
    product_line = _detect_product_line(message, models)

    return RouteResult(intent, product_line, models, confidence="llm")


def check_contact_response(message: str, session) -> RouteResult | None:
    """
    检查用户是否在回复留资请求（上下文感知）
    当上一轮系统引导了留资，且当前消息包含联系信息时，识别为留资回复
    """
    if not session:
        return None

    # 上一轮是否做过留资引导
    was_lead_prompted = session.lead_prompted
    if not was_lead_prompted:
        return None

    # 检查当前消息是否包含联系信息特征
    contact_patterns = [
        r"1[3-9]\d{9}",                    # 手机号
        r"[\w.+-]+@[\w-]+\.[\w.]+",         # 邮箱
    ]
    contact_keywords = [
        "姓名", "名字", "我叫", "我是",
        "电话", "手机", "微信",
        "单位", "学校", "大学", "研究所", "公司", "实验室",
    ]

    has_contact_signal = False
    # 有手机号或邮箱
    for pattern in contact_patterns:
        if re.search(pattern, message):
            has_contact_signal = True
            break
    # 有联系信息关键词
    if not has_contact_signal:
        keyword_count = sum(1 for kw in contact_keywords if kw in message)
        if keyword_count >= 2:  # 至少包含两个联系信息关键词
            has_contact_signal = True

    if has_contact_signal:
        return RouteResult(INTENT_PROVIDE_CONTACT, confidence="rule")

    return None


