# 当前路由规则说明

主入口：`router.route(message, history, session)`。**按下面顺序执行，命中即返回，不再往后走。**

---

## 一、整体顺序（5 步 + 产品线）

| 步骤 | 名称 | 条件 | 返回 |
|------|------|------|------|
| 1 | 留资回复检查 | 有 session 且上一轮做过留资引导，且当前消息含电话/邮箱或≥2 个联系类关键词 | `provide_contact` |
| 2 | 硬规则护栏 | 命中竞品品牌 或 故障维修关键词 | `competitor` / `fault_repair` |
| 3 | **LLM 主路由** | 调用 LLM 输出 JSON，解析成功则用其结果 | `primary_intent`（八选一）+ product_line + models + tone |
| 4 | 规则兜底 | 按下面「规则兜底优先级」逐条匹配 | 对应 intent + product_line + models |
| 5a | Embedding 匹配 | intent_matcher 命中且通过护栏 | 匹配到的 intent + product_line + models |
| 5b | Embedding 护栏不通过 | 同上但 `_allow_embedding_intent` 为 False | 转 **LLM 兜底** |
| 6 | LLM 兜底 | 纯 LLM 分类，八选一 | 同上 |

**产品线（product_line）**：在 2 / 3 / 4 / 5 里都用同一套逻辑计算：先 `_extract_models(message)`（只认电镜型号 SEM/DB/HEM/TH-F），再 `_detect_product_line(message, models)`（电镜关键词 → 电镜；否则按 PRODUCT_LINE_KEYWORDS 顺序匹配：自旋共振、气体吸附、量子传感、石油勘探、微弱信号测量；都不中为「未知」）。

---

## 二、硬规则护栏（第 2 步）

- **竞品**：消息里出现 COMPETITOR_KEYWORDS 任一（蔡司、zeiss、日立、赛默飞、布鲁克、捷欧、牛津、飞纳、泰思肯等）→ `competitor`。
- **故障**：消息里出现 FAULT_KEYWORDS 任一（故障、报错、坏了、维修、无法开机、图像模糊等）→ `fault_repair`。
- 都不中 → 返回 None，进入第 3 步。

---

## 三、LLM 主路由（第 3 步）

- 调用一次 LLM，要求输出**严格 JSON**，包含：`primary_intent`（八选一）、`secondary_intents`（可选，最多 2 个）、`tone`、`reason`。
- **八选一**：product_param, model_compare, scene_recommend, fault_repair, business_inquiry, competitor, general_admin, greeting。
- Prompt 里的要求包括：
  - 「复合意图（如想买+场景）」→ primary 用 business_inquiry，secondary 可带 scene_recommend / product_param。
  - 没有写「介绍X系列」必须归哪一类，完全由模型自己判断。
- **没有写**「介绍/介绍一下」要优先 product_param 还是 business_inquiry，所以：
  - 「给我介绍下自旋共振系列」可能被归成 product_param；
  - 「给我介绍下量子传感系列」可能被归成 business_inquiry（模型容易把「介绍+咨询」偏向商务）。
- 解析失败或 primary 不在八类里 → 返回 None，进入第 4 步。

---

## 四、规则兜底（第 4 步）— 仅当 LLM 主路由未返回时执行

**注意**：这里所有判断都是「消息里是否包含某类关键词」，**不包含「介绍」「系列」**。所以「给我介绍下X系列」在没被第 3 步接住时，会按下面顺序被第一条命中的规则接住：

| 优先级 | 条件 | 意图 |
|--------|------|------|
| 1 | 命中竞品品牌关键词 | competitor |
| 2 | 命中商务关键词（多少钱、价格、报价、想买、购买、预约、试用等） | business_inquiry |
| 3 | 命中故障关键词 | fault_repair |
| 3.5 | 提取到 ≥2 个电镜型号（SEM/DB/HEM/TH-F） | model_compare |
| 4 | 像行政问句（地址、电话、官网、人工客服等） | general_admin |
| 5 | 命中寒暄关键词 且 消息长度 < 20 | greeting |
| 6 | ≥2 个型号 或 命中对比关键词（区别、对比、比较、差异等）且 ≥2 型号 | model_compare |
| 7 | 有型号 且 命中参数关键词（分辨率、参数、规格、配置等） | product_param |
| 8 | 有型号（且前面都没中） | product_param |
| 9 | 无型号但命中参数关键词 | product_param |
| 10 | 命中场景/推荐关键词（推荐、建议、适合、应用、场景等） | scene_recommend |
| 11 | 像技术问句（问句信号 + 技术信号都命中） | product_param |
| — | 以上都不中 | **返回 None** → 进入第 5 步 Embedding |

对「给我介绍下自旋共振/电子显微镜/量子传感系列」：
- **没有**「介绍」「系列」单独规则；
- 没有「多少钱、想买」等 → 不中优先级 2；
- 没有电镜型号 → 不中 3.5/6/7/8；
- 「介绍」不在参数/场景/技术关键词里 → 可能不中 9/10/11；
- 因此这类句子**多数会在第 3 步被 LLM 主路由接住**，意图完全由 LLM 输出决定；若 LLM 主路由失败，才可能落到规则 9/10/11（若恰好命中参数或场景词）或最后进 Embedding/LLM 兜底。

---

## 五、Embedding 匹配（第 5 步）

- 用 `intent_examples.json` 里的示例做语义匹配（Top-K 投票 + 相似度/置信度阈值）。
- 若命中某 intent，还要过 **护栏** `_allow_embedding_intent(message, intent)`：
  - scene_recommend：消息里必须带 SCENE_KEYWORDS；
  - business_inquiry：必须带 BUSINESS_KEYWORDS；
  - general_admin：必须像行政问句；
  - greeting：必须带 GREETING_KEYWORDS。
- 护栏不通过 → 不采用 embedding 结果，改为调用 **LLM 兜底**（第 6 步）。

---

## 六、LLM 兜底（第 6 步）

- 纯 LLM 分类，prompt 明确「八选一」。
- **判定规则里有一条**：「只要涉及购买、报价、订货、交付、质保、预约参观、**销售咨询**，一律优先归为 business_inquiry。」
- 「介绍X系列」容易被模型理解为「销售/产品咨询」→ 偏向 business_inquiry。
- 没有写「仅问产品线介绍、无购买意向时归 product_param」。

---

## 七、和「介绍X系列」问题的对应关系

1. **多数情况**：「给我介绍下X系列」会在 **第 3 步 LLM 主路由** 被接住，意图由 LLM 一次决定，**没有统一规定**这类话必须走 product_param 还是 business_inquiry，所以会出现：
   - 自旋共振/电子显微镜 → product_param → 走知识库 → 易空；
   - 量子传感 → business_inquiry → 走 Memory Map → 回答好。
2. **规则兜底**里没有「介绍」「系列」的专门规则，也没有「产品线概览」单独意图；若第 3 步失败，这类句子可能命中「参数」或「场景」关键词才进 product_param / scene_recommend，否则进 Embedding 或 LLM 兜底。
3. **LLM 兜底**里「销售咨询」优先 business_inquiry，会进一步把「介绍X系列」往商务询价推，导致不一致和「有时走库、有时不走库」。

**结论**：问题确实在路由规则和 prompt 设计上——没有把「介绍某条产品线/系列」统一成一种意图（或统一成先走技术参数再兜底），也没有在 LLM 主路由/兜底的 prompt 里明确这类话的归类，所以才会出现同类问法、不同意图、不同体验的情况。
