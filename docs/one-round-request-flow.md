# 一轮请求完整流程

## 一、当前系统（现有实现）

从 `POST /api/chat` 到 SSE 结束的整条链路如下。

```
用户发送 message
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 1. 入口 (server.py chat())                                        │
│    - session_id 为空则新建，否则取已有 session                      │
│    - session.add_user_message(message)                              │
│    - 提取联系信息：lead_strategy.extract_contact_info(message)      │
│      若有则 session.set_contact(contact)                            │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 2. 路由 router.route(message, history, session)                   │
│    顺序（命中即返回）：                                             │
│    (1) check_contact_response → 留资回复 → intent=provide_contact  │
│    (2) route_by_hard_rules   → 竞品/故障 → competitor/fault_repair │
│    (3) route_by_llm_structured → LLM 出 JSON → primary_intent 等   │
│    (4) route_by_rules        → 关键词规则兜底                      │
│    (5) route_by_embedding    → 语义匹配 + 护栏                     │
│    (6) route_by_llm          → LLM 兜底八选一                     │
│    得到：RouteResult(intent, product_line, models, ...)            │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 3. 打点与 session 更新                                             │
│    - question_analytics.log_question_event(...)                   │
│    - session.lead_prompted = False                                 │
│    - session.last_intent / current_product_line / update_models   │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 4. 意图分发 _handle_intent(session, message, route_result)        │
│    先 yield _sse_event("meta", { intent, product_line, ... })     │
│    再按 intent 分支：                                              │
│    - provide_contact  → _handle_contact_response                  │
│    - greeting         → 固定话术                                  │
│    - general_admin     → 固定话术                                  │
│    - fault_repair      → 固定话术 + _check_lead_guidance           │
│    - business_inquiry → _handle_business_inquiry                  │
│    - competitor        → _handle_competitor                       │
│    - product_param     → _handle_product_param                    │
│    - model_compare     → _handle_model_compare                     │
│    - scene_recommend   → _handle_scene_recommend                  │
│    - 其他              → 兜底寒暄                                  │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 5. 各 handler 内部（以 product_param / business_inquiry 为例）    │
│                                                                   │
│  product_param:                                                   │
│    - product_line = route_result 或 session 或 "电镜"             │
│    - knowledge.search_product_params(product_line, message)       │
│    - 无结果 → 固定「暂无详细资料」+ 留资引导 → done                │
│    - 有结果 → _format_kb_results → LLM(PRODUCT_PARAM_*, 流式)     │
│    - _check_lead_guidance → 可选追加留资 → session.add_assistant  │
│                                                                   │
│  business_inquiry:                                                │
│    - LLM(BUSINESS_CONSULTANT_SYSTEM + history + question) 一次   │
│    - 异步 dialog_planner.plan_dialogue_turn 取 lead_signal_score │
│    - decide_lead_strategy_with_signal(session, intent, score)      │
│    - get_lead_guidance_text(strategy, intent) 追加                │
│    - yield text + guidance → add_assistant → done                 │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 6. SSE 输出                                                       │
│    - meta: 路由结果                                               │
│    - text / text_chunk: 回复内容                                   │
│    - done: 结束                                                   │
└──────────────────────────────────────────────────────────────────┘
```

**小结（当前）**：路由决定唯一 intent → 进对应 handler → 该 handler 内再决定是否查知识库、调哪类 prompt、是否留资；知识库由 handler 按 product_line 直接查，无「LLM 决定是否查库」这一步。

---

## 二、讨论中的目标流程（单 LLM + 认知图 + 按需知识库）

下面是一轮请求在「单 LLM + 认知图 + 由 LLM 决定是否查知识库 + 留资结构化」下的整体流程（不依赖 function call，知识库在服务端直接查）。

```
用户发送 message
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 1. 入口与 session                                                 │
│    - 与当前一致：get_or_create(session_id)、add_user_message、     │
│      extract_contact_info / set_contact                           │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 2. 最少必要分流（保留）                                           │
│    (1) 留资回复：上一轮引导过留资且本条含电话/邮箱等               │
│        → 存联系信息、固定回复 → 直接 done                          │
│    (2) 竞品/故障：命中关键词 → 不交给主 LLM，走「带约束的 LLM」    │
│        （感谢+介绍自家+合规回绝+引导人工 / 关心+转人工）→ done     │
│    未命中 (1)(2) → 进入主流程                                     │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 3. 认知图准备（可缓存）                                           │
│    - 取 render_full_memory_map() 或精简版                         │
│    - 结果可缓存，避免每请求重复渲染                                │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 4 与 5 并行执行                                                   │
│                                                                   │
│   ┌─────────────────────────┐  ┌─────────────────────────────┐   │
│   │ 4. 第一轮 LLM（决策轮） │  │ 5. 知识库推测性检索          │   │
│   │ - system: 认知图+格式   │  │ - 用轻量规则从 message 推断  │   │
│   │ - user: 历史+当前消息   │  │   product_line（如现有       │   │
│   │ - 输出 JSON:            │  │   _detect_product_line）     │   │
│   │   need_kb, product_line,│  │ - 异步执行：                │   │
│   │   query, lead_strength, │  │   knowledge.search_product_ │   │
│   │   escalate_to_human     │  │   params(product_line, msg) │   │
│   └───────────┬─────────────┘  └──────────────┬──────────────┘   │
│               │                               │                   │
└───────────────┼───────────────────────────────┼──────────────────┘
                │                               │
                ▼                               ▼
┌──────────────────────────────────────────────────────────────────┐
│ 5'. 合并结果，确定 kb_results                                    │
│    - 若 need_kb 且 LLM 的 product_line/query 与推测一致：       │
│      直接采用步骤 5 的检索结果                                    │
│    - 若 need_kb 但 query 不同：用 LLM 的 query 再查一次（或仅用  │
│      已有结果，视策略定）                                         │
│    - 若 need_kb 为 false：丢弃步骤 5 结果，kb_results = []       │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 6. 第二轮 LLM 调用（生成回复）                                    │
│    - system: 同一份认知图 + 沟通准则 + 竞品/故障边界（若未在 2 拦截）│
│    - user: 对话历史 + 当前 message                                 │
│    - 若合并后 kb_results 非空：                                   │
│      追加一段「以下为知识库检索结果（仅作参考）」+ _format_kb_results│
│    - 要求：根据认知图（及可选知识库片段）生成一条自然回复；         │
│      若为竞品/故障类（若未在 2 拦截）按「感谢+自家+回绝+人工」等   │
└──────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│ 7. 留资与输出                                                     │
│    - 根据第一轮解析出的 lead_strength：                            │
│      none   → 不追加留资话术                                       │
│      soft   → 追加温和留资一句                                     │
│      strong → 追加标准留资话术（姓名、单位、电话等）                │
│    - session.lead_prompted = (是否追加了留资)                      │
│    - session.add_assistant_message(完整回复)                        │
│    - yield meta（可选：need_kb, product_line, lead_strength）      │
│    - yield text / text_chunk → done                                │
└──────────────────────────────────────────────────────────────────┘
```

**小结（目标）**：  
- 分流只做「留资回复」和「竞品/故障」两类，其余统一进单 LLM 主流程。  
- 知识库不靠规则触发，由第一轮 LLM 的 `need_kb + product_line + query` 决定，服务端直接调 `knowledge.search_*`。  
- 认知图可缓存；知识库可异步/推测性查以优化延迟；留资由结构化 `lead_strength` 控制，保证一致性。

---

## 三、对照简表

| 环节           | 当前实现                         | 目标流程（讨论版）                           |
|----------------|----------------------------------|----------------------------------------------|
| 分流           | 多级路由得到唯一 intent          | 仅：留资回复、竞品/故障，其余进主流程        |
| 知识库何时查   | 由 intent（如 product_param）决定 | 由第一轮 LLM 输出 need_kb + product_line + query |
| 知识库怎么查   | handler 内直接 knowledge.search_* | 同上，服务端直接查，无 function call         |
| 回复谁生成     | 各 handler 各自 prompt/逻辑      | 统一由「认知图 + 可选 KB」的第二轮 LLM 生成  |
| 留资           | 各 handler 内 _check_lead_guidance 或 planner+signal | 第一轮 LLM 输出 lead_strength，下游按档位追加话术 |
| 认知图         | 部分 prompt 注入 Memory Map      | 主流程统一注入，可缓存、可精简/分层          |

---

## 四、其他架构想法（在 4∥5 并行基础上的补充）

- **步骤 4 输出兜底**：若 LLM 未返回合法 JSON 或缺少字段，约定默认值（如 `need_kb=false`、`lead_strength=soft`），保证流程不中断，仍可进入步骤 6 生成回复。
- **知识库结果短缓存**：对同一 session 内相同 `(product_line, query)` 的检索结果做短 TTL 缓存（如 60s），多轮相似追问时复用，减轻 FastGPT 压力、略降延迟。
- **步骤 6 流式输出**：生成轮用流式接口，先推 `meta`（含 need_kb、lead_strength），再 `text_chunk` 逐段推，最后 `done`，前端可边收边渲染。
- **可观测打点**：每轮落库或上报 `need_kb`、`product_line`、`lead_strength`、是否使用推测 KB、步骤 4 解析是否成功，便于调 prompt 和并行策略。
- **竞品/故障分支的认知图**：分流后的竞品/故障回复也注入精简认知图（或仅相关产品线），让「感谢+介绍自家+回绝+人工」有据可依，避免空泛。
