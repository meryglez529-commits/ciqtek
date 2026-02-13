# 标签数据源与后端返回说明（用于核对「商务询价/技术参数」显示）

## 1. 气泡左上角标签的数据源

- **来源**：前端收到的 **SSE 流里第一条 `meta` 事件** 中的字段 **`intent`**。
- **展示方式**：前端用本地映射表 `INTENT_LABELS[data.intent]` 转成中文文案，再渲染到气泡左上角。
- **代码位置**：
  - 后端发送 meta：`server.py` 中 `_handle_intent()` 内 `yield _sse_event("meta", { "intent": intent, ... })`，其中的 `intent` 来自 **`route_result.intent`**（即本请求 `router.route()` 的返回值）。
  - 前端使用：`static/index.html` 中解析 SSE 时 `if (data.type === 'meta')` 里取 `metaLabel = INTENT_LABELS[data.intent]`，并在 `addMessage(..., metaLabel)` 里把该文案画在气泡左上角。

**结论**：标签 = 当次请求后端返回的 **`meta.intent`**，经 **`INTENT_LABELS`** 映射后显示。若后端按新架构只返回 `unified`，前端应显示「智能回复」；若仍显示「商务询价」「技术参数」，说明当时收到的 `meta.intent` 仍是 `business_inquiry` / `product_param`（即后端或部署未按新架构，或请求未走当前后端）。

---

## 2. 后端实际返回的 meta 内容

- **何时发送**：每次 `/api/chat` 的 SSE 流中，在 `text` / `text_chunk` 之前会先发一条 **`meta`** 事件。
- **内容**：由 `server.py` 中 `_handle_intent()` 构造，包含：
  - `intent`：本轮的意图，来自 **`route_result.intent`**（由 `router.route(message, history, session)` 得到）；
  - `session_id`、`product_line`、`models`、`confidence`、`secondary_intents`、`tone`、`reason` 等（若有）。
- **新架构下**：除留资回复、竞品、故障外，`router.route()` 一律返回 `intent="unified"`，故 **后端实际返回** 的 `meta.intent` 应为 **`"unified"`**。可用浏览器开发者工具 → Network → 选 `/api/chat` → 看 Response 里第一条 `data: {"type":"meta",...}` 中的 `intent` 字段确认。

**结论**：要确认「后端实际返回」是否为新架构，只需看该条 **SSE `meta` 事件里的 `intent`** 是否为 `unified`（以及竞品/故障/留资时为对应值）。

---

## 3. 如何用 Debug 模式核对

开启 **Debug 模式** 后，每条回复会附带本轮的节点信息与耗时，其中会包含：

- **route**：本请求路由结果（含 `intent`、`confidence` 等）及路由耗时；
- 若走统一主流程，还会有 **decision_speculative_kb**、**merge**、**reply** 等节点及各自输出摘要与耗时。

据此可核对：

1. **标签数据源**：前端展示的标签是否与 Debug 里 **route** 节点的 `output.intent` 一致（应完全一致，因标签即来自该 intent）。
2. **后端实际返回**：Debug 中 **route** 的 `output.intent` 即后端写入 `meta.intent` 的值；若为 `unified` 而界面仍显示「商务询价/技术参数」，则问题在前端映射或缓存；若为 `business_inquiry`/`product_param`，则说明当前请求未按新架构路由。

---

## 4. Debug 模式（如何开启与查看）

- **开启方式**：聊天输入框左侧勾选 **「Debug 模式」** 后发送消息。
- **后端**：请求体带 `debug: true` 时，SSE 流中会多出若干条 `type: "debug"` 事件，每条包含 `node`（节点名）、`output`（该节点输出摘要）、`elapsed_ms`（该节点耗时毫秒）。
- **前端**：收到 `done` 后，若本轮有 debug 事件，会在该条回复气泡下方展示可折叠的 **「Debug：各节点输出与耗时」** 表格，便于核对：
  - **route** 节点的 `output.intent` = 后端写入 `meta.intent` 的值 = 前端用来映射成气泡左上角标签的源；
  - 若此处为 `unified` 而界面仍显示「商务询价/技术参数」，则问题在前端或缓存；若此处为 `business_inquiry`/`product_param`，则说明当前请求未按新架构路由。
- **关闭**：取消勾选 Debug 模式后发送，则不会收到 debug 事件，界面也不展示节点列表。
