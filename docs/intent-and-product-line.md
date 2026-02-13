# 意图分类与产品线（知识库检索条件）

## 1. 意图分类流程（代码入口：`router.py`）

主入口：`route(message, history, session)`，**顺序**如下：

| 顺序 | 步骤 | 函数 | 说明 |
|------|------|------|------|
| 1 | 留资回复检查 | `check_contact_response(message, session)` | 是否在「等留资」状态下发了电话/邮箱等 → `provide_contact` |
| 2 | 硬规则护栏 | `route_by_hard_rules(message)` | 竞品品牌、故障报修关键词 → 直接返回对应 intent |
| 3 | **LLM 主路由** | `route_by_llm_structured(message, history)` | 调用 LLM 输出 JSON：primary_intent、secondary_intents、tone、reason；并在这里算 `product_line`、`models` |
| 4 | 规则兜底 | `route_by_rules(message)` | 关键词优先级：竞品 → 商务 → 故障 → 型号对比 → 行政 → 寒暄 → 参数/场景/技术问句 |
| 5 | Embedding 匹配 | `route_by_embedding(message)` | 用 `intent_examples.json` 做语义匹配，有置信度与护栏 |
| 6 | LLM 兜底 | `route_by_llm(message, history)` | 纯 LLM 分类，八选一 |

**关键代码位置：**

- 主流程：`router.py` 第 **525–556 行** `async def route(...)`
- LLM 主路由（含 product_line）：第 **353–426 行** `route_by_llm_structured`，其中第 **417 行** `product_line = _detect_product_line(message, models)`
- 规则兜底：第 **268–326 行** `route_by_rules`
- 产品线检测：第 **250–265 行** `_detect_product_line(text, models)`
- 型号提取（仅电镜型号）：第 **146–150 行** `_extract_models(text)`，只匹配 `SEM_MODEL_PATTERN`（第 71–74 行）

---

## 2. 产品线如何决定查哪个知识库？

- 知识库按**产品线**选：`knowledge.search_product_params(product_line, message)` 里用 `config.KNOWLEDGE_BASES[product_line]["技术参数"]` 得到 dataset_id。
- **只有「技术参数」这一类会参与检索**；config 里的「应用案例」当前未在代码中使用。

`product_line` 来源：

1. 在 **router** 里由 `_detect_product_line(message, models)` 得到；
2. 若为「未知」，在 **server** 里会 fallback：`route_result.product_line or session.current_product_line or "电镜"`（例如 `_handle_product_param` 第 243 行）。

因此：**若路由给出的 product_line 是「未知」或未配置产品线，最终会用「电镜」去查知识库。**

---

## 3. 当前产品线识别逻辑（`_detect_product_line`）

```text
- 若从 message 里提取到「型号」→ 一律视为电镜（因为 _extract_models 只认 SEM/DB/HEM/TH-F）
- 若文本含电镜相关关键词（电镜、扫描电镜、sem、fib、双束、场发射、钨灯丝等）→ 电镜
- 否则 → "未知"
```

**目前没有**「自旋共振」「气体吸附」「量子传感」等关键词或型号（如 EPR100）的识别，所以：

- 「想咨询下 EPR」→ 可能走 product_param，但 product_line 为「未知」→ 实际用「电镜」查知识库 → 电镜库里没有 EPR → 返回「暂时没有找到详细资料」。
- 「自旋共振下的 EPR100，可以介绍下吗」→ 容易被 LLM 判成 **business_inquiry**（介绍+咨询）→ 走商务询价逻辑，**不会查知识库**，只走 Memory Map + 单次 LLM。

---

## 4. 回答「是否需要说自旋共振才会搜知识库？」

- **不是「说了自旋共振就一定会搜知识库」**：还要意图是 **product_param / model_compare / scene_recommend / competitor** 之一才会查知识库；若是 **business_inquiry**，当前设计就是不查知识库。
- **即使用户说了自旋共振**：目前 `_detect_product_line` 里没有对应关键词，product_line 仍是「未知」，handler 里会 fallback 成「电镜」，查的还是电镜知识库，**自旋共振知识库仍然不会被用到**。

要让「自旋共振」知识库被检索，需要至少其一：

1. 在 **`_detect_product_line`** 中根据「自旋共振」「EPR」等关键词（以及可选型号如 EPR100）返回 `product_line = "自旋共振"`；
2. 在 **`_extract_models`** 中增加自旋共振等产品线的型号正则，并在 `_detect_product_line` 里根据这些型号返回对应产品线。

这样，当意图为 product_param / scene_recommend 等时，才会用 `product_line="自旋共振"` 去查 `config.KNOWLEDGE_BASES["自旋共振"]["技术参数"]` 对应的知识库。

---

## 5. 哪些意图会查知识库？

| 意图 | 是否查知识库 | 使用的 product_line |
|------|--------------|----------------------|
| product_param | ✅ 查「技术参数」 | route_result.product_line or session or "电镜" |
| model_compare | ✅ 查「技术参数」 | 同上 |
| scene_recommend | ✅ 查「技术参数」；无结果时用 product_catalog 兜底 | 同上 |
| competitor | ✅ 查「技术参数」（自家产品资料） | 同上 |
| business_inquiry | ❌ 不查知识库，只用 Memory Map + LLM | - |

总结：**只有涉及技术参数/型号对比/场景推荐/竞品时才会到知识库检索，且检索哪个库由 product_line 决定；当前 product_line 只识别电镜，自旋共振等需在 router 里增加识别才会用到对应知识库。**
